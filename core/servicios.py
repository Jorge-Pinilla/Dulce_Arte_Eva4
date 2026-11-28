"""
Reglas de negocio compartidas por la API REST y las vistas web.

Antes (Eva 3) la lógica BOM estaba duplicada: la API lanzaba ValueError (error
500) y la vista web dejaba el stock en 0 sin avisar. Ahora ambas usan estas
funciones, que son atómicas y bloquean las filas de insumos mientras descuentan
(select_for_update) para que dos pedidos simultáneos no dejen stock negativo.
"""
from django.db import transaction
from django.utils import timezone

from .models import Despacho, Insumo, Pedido, RecetaBOM


class StockInsuficiente(Exception):
    def __init__(self, faltantes):
        self.faltantes = faltantes
        detalle = '; '.join(
            f"{f['insumo']}: requiere {f['requerido']}, disponible {f['disponible']}" for f in faltantes
        )
        super().__init__(f'Stock insuficiente. {detalle}')


class OperacionNoPermitida(Exception):
    pass


def _receta_bloqueada(producto):
    receta = list(RecetaBOM.objects.filter(producto=producto))
    insumos = Insumo.objects.select_for_update().in_bulk([r.insumo_id for r in receta])
    return receta, insumos


@transaction.atomic
def descontar_insumos_bom(producto):
    """Descuenta del inventario los insumos de la receta. Todo o nada."""
    receta, insumos = _receta_bloqueada(producto)

    faltantes = []
    for item in receta:
        insumo = insumos[item.insumo_id]
        if insumo.stock_actual < item.cantidad_necesaria:
            faltantes.append({
                'insumo': insumo.nombre,
                'requerido': str(item.cantidad_necesaria),
                'disponible': str(insumo.stock_actual),
            })
    if faltantes:
        raise StockInsuficiente(faltantes)

    for item in receta:
        insumo = insumos[item.insumo_id]
        insumo.stock_actual -= item.cantidad_necesaria
        insumo.save(update_fields=['stock_actual'])


@transaction.atomic
def devolver_insumos_bom(producto):
    """Devuelve al inventario los insumos (pedido anulado antes de prepararse)."""
    receta, insumos = _receta_bloqueada(producto)
    for item in receta:
        insumo = insumos[item.insumo_id]
        insumo.stock_actual += item.cantidad_necesaria
        insumo.save(update_fields=['stock_actual'])


@transaction.atomic
def crear_pedido_con_despacho(*, usuario, producto, detalles_diseno, fecha_entrega,
                              nombre_cliente=None, direccion_entrega=None):
    """Registra el pedido, descuenta el BOM y genera la ruta de despacho."""
    descontar_insumos_bom(producto)
    pedido = Pedido.objects.create(
        cliente=usuario,
        nombre_cliente=nombre_cliente,
        producto=producto,
        detalles_diseno=detalles_diseno,
        fecha_entrega=fecha_entrega,
        estado='RECIBIDO',
    )
    Despacho.objects.create(
        pedido=pedido,
        direccion_entrega=direccion_entrega or 'Retiro en tienda',
        confirmacion_firma=False,
    )
    return pedido


@transaction.atomic
def eliminar_pedido(pedido):
    """Si el pedido aún no entra a cocina, se devuelven sus insumos."""
    if pedido.estado == 'RECIBIDO':
        devolver_insumos_bom(pedido.producto)
    pedido.delete()


@transaction.atomic
def confirmar_entrega(despacho, usuario, foto=None, firma=None):
    """Cierra el despacho con foto y/o firma y mueve el pedido a DESPACHADO."""
    if despacho.confirmacion_firma:
        raise OperacionNoPermitida('Este despacho ya fue confirmado.')
    if despacho.pedido.estado != 'LISTO':
        raise OperacionNoPermitida('Solo se pueden entregar pedidos en estado "Listo para Despacho".')
    if not foto and not firma:
        raise OperacionNoPermitida('Debes adjuntar la foto del comprobante o la firma del cliente.')

    if foto:
        despacho.foto_comprobante = foto
    if firma:
        despacho.firma_cliente = firma
    despacho.confirmacion_firma = True
    despacho.entregado_en = timezone.now()
    if usuario.role == 'REPARTIDOR':
        despacho.repartidor = usuario
    despacho.save()

    pedido = despacho.pedido
    pedido.estado = 'DESPACHADO'
    pedido.save(update_fields=['estado'])
    return despacho
