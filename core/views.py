import base64
import binascii
import uuid
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.shortcuts import render, redirect, get_object_or_404
from django.utils.dateparse import parse_datetime
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import servicios
from .models import ESTADOS_KANBAN, Pedido, Insumo, Despacho, Producto, RecetaBOM, User

# Multiplicador base para garantizar stock inicial suficiente para 15 pasteles
CANTIDAD_PASTELES_STOCK = 15

# Catálogo maestro de recetas e ingredientes basado en la lista consolidada
RECETAS_CATALOGO = {
    "Pastel de fresa": {
        "precio": 19990,
        "ingredientes": [
            {"nombre": "Harina de Trigo", "unidad": "Kg", "cantidad": 0.40},
            {"nombre": "Azúcar Flor / Glas", "unidad": "Kg", "cantidad": 0.30},
            {"nombre": "Mantequilla", "unidad": "Kg", "cantidad": 0.20},
            {"nombre": "Huevos", "unidad": "Unidades", "cantidad": 4.00},
            {"nombre": "Leche Entera", "unidad": "Litros", "cantidad": 0.25},
            {"nombre": "Polvo de Hornear", "unidad": "Kg", "cantidad": 0.02},
            {"nombre": "Esencia de Vainilla", "unidad": "Litros", "cantidad": 0.01},
            {"nombre": "Fresas Frescas", "unidad": "Kg", "cantidad": 0.50},
            {"nombre": "Crema para Batir", "unidad": "Litros", "cantidad": 0.40},
        ]
    },
    "Tiramisú": {
        "precio": 21990,
        "ingredientes": [
            {"nombre": "Queso Mascarpone", "unidad": "Kg", "cantidad": 0.50},
            {"nombre": "Huevos", "unidad": "Unidades", "cantidad": 5.00},
            {"nombre": "Azúcar Granulada", "unidad": "Kg", "cantidad": 0.20},
            {"nombre": "Café Espresso", "unidad": "Litros", "cantidad": 0.30},
            {"nombre": "Bizcochos de Soletilla", "unidad": "Kg", "cantidad": 0.30},
            {"nombre": "Cacao en Polvo", "unidad": "Kg", "cantidad": 0.05},
            {"nombre": "Licor (Amaretto/Ron)", "unidad": "Litros", "cantidad": 0.05},
        ]
    },
    "Pastel de zanahoria": {
        "precio": 17990,
        "ingredientes": [
            {"nombre": "Zanahoria Rallada", "unidad": "Kg", "cantidad": 0.40},
            {"nombre": "Harina de Trigo", "unidad": "Kg", "cantidad": 0.35},
            {"nombre": "Azúcar Moreno", "unidad": "Kg", "cantidad": 0.30},
            {"nombre": "Huevos", "unidad": "Unidades", "cantidad": 4.00},
            {"nombre": "Aceite Vegetal", "unidad": "Litros", "cantidad": 0.20},
            {"nombre": "Canela en Polvo", "unidad": "Kg", "cantidad": 0.01},
            {"nombre": "Nuez Moscada", "unidad": "Kg", "cantidad": 0.005},
            {"nombre": "Polvo de Hornear", "unidad": "Kg", "cantidad": 0.015},
            {"nombre": "Bicarbonato de Sodio", "unidad": "Kg", "cantidad": 0.01},
            {"nombre": "Nueces Picadas", "unidad": "Kg", "cantidad": 0.15},
            {"nombre": "Queso Crema", "unidad": "Kg", "cantidad": 0.30},
            {"nombre": "Mantequilla", "unidad": "Kg", "cantidad": 0.10},
            {"nombre": "Azúcar Flor / Glas", "unidad": "Kg", "cantidad": 0.20},
        ]
    },
    "Torta Selva Negra": {
        "precio": 23990,
        "ingredientes": [
            {"nombre": "Harina de Trigo", "unidad": "Kg", "cantidad": 0.35},
            {"nombre": "Cacao en Polvo", "unidad": "Kg", "cantidad": 0.10},
            {"nombre": "Azúcar Granulada", "unidad": "Kg", "cantidad": 0.30},
            {"nombre": "Huevos", "unidad": "Unidades", "cantidad": 5.00},
            {"nombre": "Mantequilla", "unidad": "Kg", "cantidad": 0.15},
            {"nombre": "Cerezas en Almíbar", "unidad": "Kg", "cantidad": 0.30},
            {"nombre": "Crema para Batir", "unidad": "Litros", "cantidad": 0.50},
            {"nombre": "Chocolate Amargo (Virutas)", "unidad": "Kg", "cantidad": 0.15},
        ]
    },
    "Pastel de colibrí": {
        "precio": 20990,
        "ingredientes": [
            {"nombre": "Harina de Trigo", "unidad": "Kg", "cantidad": 0.40},
            {"nombre": "Azúcar Granulada", "unidad": "Kg", "cantidad": 0.30},
            {"nombre": "Aceite Vegetal", "unidad": "Litros", "cantidad": 0.20},
            {"nombre": "Huevos", "unidad": "Unidades", "cantidad": 3.00},
            {"nombre": "Plátanos Maduros", "unidad": "Kg", "cantidad": 0.35},
            {"nombre": "Piña Triturada", "unidad": "Kg", "cantidad": 0.25},
            {"nombre": "Nueces Pecanas", "unidad": "Kg", "cantidad": 0.15},
            {"nombre": "Canela en Polvo", "unidad": "Kg", "cantidad": 0.01},
            {"nombre": "Queso Crema", "unidad": "Kg", "cantidad": 0.30},
        ]
    },
    "Pastel de café": {
        "precio": 18990,
        "ingredientes": [
            {"nombre": "Harina de Trigo", "unidad": "Kg", "cantidad": 0.35},
            {"nombre": "Azúcar Granulada", "unidad": "Kg", "cantidad": 0.25},
            {"nombre": "Mantequilla", "unidad": "Kg", "cantidad": 0.25},
            {"nombre": "Huevos", "unidad": "Unidades", "cantidad": 4.00},
            {"nombre": "Café Espresso", "unidad": "Litros", "cantidad": 0.15},
            {"nombre": "Polvo de Hornear", "unidad": "Kg", "cantidad": 0.015},
            {"nombre": "Leche Entera", "unidad": "Litros", "cantidad": 0.15},
            {"nombre": "Azúcar Flor / Glas", "unidad": "Kg", "cantidad": 0.20},
        ]
    },
    "Pastel de plátano": {
        "precio": 16990,
        "ingredientes": [
            {"nombre": "Plátanos Maduros", "unidad": "Kg", "cantidad": 0.45},
            {"nombre": "Harina de Trigo", "unidad": "Kg", "cantidad": 0.35},
            {"nombre": "Azúcar Granulada", "unidad": "Kg", "cantidad": 0.25},
            {"nombre": "Mantequilla", "unidad": "Kg", "cantidad": 0.15},
            {"nombre": "Huevos", "unidad": "Unidades", "cantidad": 3.00},
            {"nombre": "Bicarbonato de Sodio", "unidad": "Kg", "cantidad": 0.01},
            {"nombre": "Yogur / Leche", "unidad": "Litros", "cantidad": 0.15},
        ]
    },
    "Pastel de terciopelo rojo": {
        "precio": 22990,
        "ingredientes": [
            {"nombre": "Harina de Trigo", "unidad": "Kg", "cantidad": 0.40},
            {"nombre": "Cacao en Polvo", "unidad": "Kg", "cantidad": 0.03},
            {"nombre": "Azúcar Granulada", "unidad": "Kg", "cantidad": 0.35},
            {"nombre": "Mantequilla", "unidad": "Kg", "cantidad": 0.20},
            {"nombre": "Huevos", "unidad": "Unidades", "cantidad": 3.00},
            {"nombre": "Colorante Rojo", "unidad": "Litros", "cantidad": 0.01},
            {"nombre": "Suero de Leche", "unidad": "Litros", "cantidad": 0.25},
            {"nombre": "Vinagre Blanco", "unidad": "Litros", "cantidad": 0.01},
            {"nombre": "Queso Crema", "unidad": "Kg", "cantidad": 0.35},
        ]
    },
    "Pastel de almendras": {
        "precio": 21990,
        "ingredientes": [
            {"nombre": "Harina de Almendra", "unidad": "Kg", "cantidad": 0.25},
            {"nombre": "Harina de Trigo", "unidad": "Kg", "cantidad": 0.20},
            {"nombre": "Azúcar Granulada", "unidad": "Kg", "cantidad": 0.25},
            {"nombre": "Mantequilla", "unidad": "Kg", "cantidad": 0.20},
            {"nombre": "Huevos", "unidad": "Unidades", "cantidad": 4.00},
            {"nombre": "Extracto de Almendra", "unidad": "Litros", "cantidad": 0.01},
            {"nombre": "Almendras Laminadas", "unidad": "Kg", "cantidad": 0.10},
        ]
    },
    "Pastel de arándanos": {
        "precio": 19990,
        "ingredientes": [
            {"nombre": "Harina de Trigo", "unidad": "Kg", "cantidad": 0.35},
            {"nombre": "Azúcar Granulada", "unidad": "Kg", "cantidad": 0.25},
            {"nombre": "Mantequilla", "unidad": "Kg", "cantidad": 0.18},
            {"nombre": "Huevos", "unidad": "Unidades", "cantidad": 3.00},
            {"nombre": "Arándanos Frescos", "unidad": "Kg", "cantidad": 0.35},
            {"nombre": "Ralladura de Limón", "unidad": "Kg", "cantidad": 0.02},
            {"nombre": "Leche Entera", "unidad": "Litros", "cantidad": 0.15},
        ]
    },
    "Pastel de frambuesa y almendra": {
        "precio": 24990,
        "ingredientes": [
            {"nombre": "Harina de Almendra", "unidad": "Kg", "cantidad": 0.20},
            {"nombre": "Harina de Trigo", "unidad": "Kg", "cantidad": 0.20},
            {"nombre": "Azúcar Granulada", "unidad": "Kg", "cantidad": 0.25},
            {"nombre": "Mantequilla", "unidad": "Kg", "cantidad": 0.20},
            {"nombre": "Huevos", "unidad": "Unidades", "cantidad": 4.00},
            {"nombre": "Frambuesas Frescas", "unidad": "Kg", "cantidad": 0.30},
            {"nombre": "Mermelada de Frambuesa", "unidad": "Kg", "cantidad": 0.15},
            {"nombre": "Almendras Laminadas", "unidad": "Kg", "cantidad": 0.10},
        ]
    }
}


def inicializar_bodega_completa():
    """Crea los insumos, productos y recetas BOM iniciales sin modificar el stock si ya existen."""
    for nombre_pastel, datos in RECETAS_CATALOGO.items():
        producto, _ = Producto.objects.get_or_create(
            nombre=nombre_pastel,
            defaults={
                'descripcion': f'Delicioso {nombre_pastel} artesanal con ingredientes seleccionados.',
                'precio_base': datos["precio"]
            }
        )

        for ing in datos["ingredientes"]:
            stock_minimo_15_pasteles = round(ing["cantidad"] * CANTIDAD_PASTELES_STOCK, 2)
            
            insumo_obj, _ = Insumo.objects.get_or_create(
                nombre=ing["nombre"],
                defaults={
                    'unidad_medida': ing["unidad"],
                    'stock_actual': stock_minimo_15_pasteles,
                    'stock_critico': round(stock_minimo_15_pasteles * 0.2, 2)
                }
            )

            RecetaBOM.objects.get_or_create(
                producto=producto,
                insumo=insumo_obj,
                defaults={'cantidad_necesaria': ing["cantidad"]}
            )


def rol_efectivo(user):
    """Un superusuario (createsuperuser) se trata siempre como ADMIN."""
    return 'ADMIN' if user.is_superuser else user.role


def tiene_rol(request, roles, mensaje='No tienes permisos para realizar esta acción.'):
    if rol_efectivo(request.user) in roles:
        return True
    messages.error(request, mensaje)
    return False


# --- AUTENTICACIÓN Y REGISTRO ---

def registro_view(request):
    """Registro de nuevos usuarios. Solo roles operativos: ADMIN y DUEÑO los asigna un administrador."""
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        username = (request.POST.get('username') or '').strip()
        email = (request.POST.get('email') or '').strip()
        password = request.POST.get('password') or ''
        role = request.POST.get('role')

        if not username or not email or not password:
            messages.error(request, 'Todos los campos son obligatorios.')
        elif role not in User.ROLES_AUTOREGISTRO:
            # Antes cualquiera podía registrarse como ADMIN (escalamiento de privilegios).
            messages.error(request, 'Rol no permitido para el registro público.')
        elif User.objects.filter(username=username).exists():
            messages.error(request, 'El nombre de usuario ya está registrado.')
        else:
            try:
                validate_password(password, user=User(username=username, email=email))
            except ValidationError as exc:
                for error in exc.messages:
                    messages.error(request, error)
            else:
                # create_user guarda la contraseña con hash (PBKDF2/Argon2), nunca en texto plano.
                user = User.objects.create_user(username=username, email=email, password=password, role=role)
                login(request, user)
                messages.success(request, f'¡Bienvenido/a {username}! Registro exitoso.')
                return redirect('dashboard')

    return render(request, 'registro.html')


def login_view(request):
    """Inicio de sesión en el sistema Dulce Arte."""
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            return redirect('dashboard')
        else:
            messages.error(request, 'Usuario o contraseña incorrectos.')
    else:
        form = AuthenticationForm()

    return render(request, 'login.html', {'form': form})


def logout_view(request):
    """Cierra la sesión activa del usuario."""
    logout(request)
    return redirect('login')


# --- VISTAS PRINCIPALES CON CONTROL DE PERMISOS ---

@login_required
def dashboard_view(request):
    """Vista principal con el resumen de la pastelería."""
    return render(request, 'dashboard.html')


@login_required
def kanban_view(request):
    """Tablero Kanban para cocina y taller. Accesible para Vendedor, Cocinero, Dueño y Admin."""
    if not tiene_rol(request, ['VENDEDOR', 'COCINERO', 'DUENO', 'ADMIN'],
                     'No tienes permisos para acceder al tablero Kanban.'):
        return redirect('dashboard')

    pedidos = Pedido.objects.select_related('producto', 'cliente').exclude(estado='DESPACHADO').order_by('fecha_entrega')
    return render(request, 'kanban.html', {'pedidos': pedidos, 'estados': ESTADOS_KANBAN})


@login_required
def inventario_view(request):
    """Vista de stock de insumos (BOM). Accesible para Cocinero, Dueño y Admin."""
    if not tiene_rol(request, ['COCINERO', 'DUENO', 'ADMIN'],
                     'No tienes permisos para gestionar el inventario (BOM).'):
        return redirect('dashboard')

    inicializar_bodega_completa()
    insumos = Insumo.objects.all().order_by('nombre')
    return render(request, 'inventario.html', {'insumos': insumos})


@login_required
def despachos_view(request):
    """Muestra las rutas activas solo para pedidos que están 'LISTO' para despacho."""
    if not tiene_rol(request, ['REPARTIDOR', 'DUENO', 'ADMIN'],
                     'No tienes permisos para acceder al módulo de despachos.'):
        return redirect('dashboard')

    despachos = Despacho.objects.select_related('pedido__producto').filter(
        confirmacion_firma=False,
        pedido__estado='LISTO'
    ).order_by('pedido__fecha_entrega')

    pedidos_sin_despacho = Pedido.objects.filter(
        despacho__isnull=True,
        estado='LISTO'
    ).order_by('fecha_entrega')

    return render(request, 'despachos.html', {
        'despachos': despachos,
        'pedidos_sin_despacho': pedidos_sin_despacho
    })


@login_required
def crear_pedido_view(request):
    """Registra pedido, descuenta BOM y genera despacho. Accesible para Vendedor, Dueño y Admin."""
    if not tiene_rol(request, ['VENDEDOR', 'DUENO', 'ADMIN'],
                     'No tienes permisos para registrar nuevos pedidos.'):
        return redirect('dashboard')

    inicializar_bodega_completa()
    productos = Producto.objects.all()

    if request.method == 'POST':
        producto = get_object_or_404(Producto, id=request.POST.get('producto_id') or 0)
        detalles = (request.POST.get('detalles_diseno') or '').strip()
        fecha_entrega = parse_datetime(request.POST.get('fecha_entrega') or '')
        if fecha_entrega and timezone.is_naive(fecha_entrega):
            fecha_entrega = timezone.make_aware(fecha_entrega)

        if not detalles or fecha_entrega is None or fecha_entrega <= timezone.now():
            messages.error(request, 'Revisa el diseño y que la fecha de entrega sea futura.')
            return render(request, 'crear_pedido.html', {'productos': productos})

        try:
            servicios.crear_pedido_con_despacho(
                usuario=request.user,
                producto=producto,
                detalles_diseno=detalles,
                fecha_entrega=fecha_entrega,
                nombre_cliente=(request.POST.get('nombre_cliente') or '').strip(),
                direccion_entrega=(request.POST.get('direccion_entrega') or '').strip(),
            )
        except servicios.StockInsuficiente as exc:
            messages.error(request, str(exc))
            return render(request, 'crear_pedido.html', {'productos': productos})

        return redirect('kanban')

    return render(request, 'crear_pedido.html', {'productos': productos})


def _firma_desde_base64(valor):
    if not valor or not valor.startswith('data:image/png;base64,'):
        return None
    try:
        contenido = base64.b64decode(valor.split(',', 1)[1], validate=True)
    except (binascii.Error, ValueError):
        return None
    if not contenido.startswith(b'\x89PNG\r\n\x1a\n'):
        return None
    return ContentFile(contenido, name=f'firma_{uuid.uuid4().hex}.png')


@login_required
@require_POST
def completar_despacho_view(request, despacho_id):
    """Procesa la entrega con firma digital y/o foto comprobante."""
    if not tiene_rol(request, ['REPARTIDOR', 'DUENO', 'ADMIN']):
        return redirect('dashboard')

    despacho = get_object_or_404(Despacho, id=despacho_id)
    try:
        servicios.confirmar_entrega(
            despacho, request.user,
            foto=request.FILES.get('foto_comprobante'),
            firma=_firma_desde_base64(request.POST.get('firma_base64')),
        )
        messages.success(request, f'Entrega del pedido #{despacho.pedido.id} confirmada.')
    except servicios.OperacionNoPermitida as exc:
        messages.error(request, str(exc))
    return redirect('despachos')


@login_required
@require_POST
def crear_despacho_manual_view(request):
    """Asigna la ruta de despacho al pedido seleccionado."""
    if not tiene_rol(request, ['DUENO', 'ADMIN']):
        return redirect('despachos')

    pedido = get_object_or_404(Pedido, id=request.POST.get('pedido_id') or 0)
    direccion = (request.POST.get('direccion_entrega') or '').strip()
    if len(direccion) < 5:
        messages.error(request, 'La dirección de entrega no es válida.')
        return redirect('despachos')

    despacho, created = Despacho.objects.get_or_create(
        pedido=pedido,
        defaults={'direccion_entrega': direccion, 'confirmacion_firma': False}
    )
    if not created:
        despacho.direccion_entrega = direccion
        despacho.confirmacion_firma = False
        despacho.save()

    return redirect('despachos')


@login_required
@require_POST
def eliminar_pedido_view(request, pedido_id):
    """Elimina un pedido desde el Kanban (si estaba RECIBIDO, devuelve los insumos)."""
    if tiene_rol(request, ['COCINERO', 'DUENO', 'ADMIN']):
        servicios.eliminar_pedido(get_object_or_404(Pedido, id=pedido_id))
    return redirect('kanban')


@login_required
@require_POST
def agregar_insumo_view(request):
    """Vista para registrar un nuevo insumo en la bodega."""
    if not tiene_rol(request, ['COCINERO', 'DUENO', 'ADMIN']):
        return redirect('dashboard')

    nombre = (request.POST.get('nombre') or '').strip()
    try:
        stock_actual = Decimal(request.POST.get('stock_actual', '0'))
        stock_critico = Decimal(request.POST.get('stock_critico', '0'))
    except InvalidOperation:
        stock_actual = stock_critico = Decimal('-1')

    if len(nombre) < 2 or stock_actual < 0 or stock_critico < 0:
        messages.error(request, 'Datos del insumo no válidos.')
    elif Insumo.objects.filter(nombre__iexact=nombre).exists():
        messages.error(request, 'Ya existe un insumo con ese nombre.')
    else:
        Insumo.objects.create(
            nombre=nombre,
            unidad_medida=request.POST.get('unidad_medida') or 'Unidades',
            stock_actual=stock_actual,
            stock_critico=stock_critico
        )
    return redirect('inventario')


@login_required
@require_POST
def reabastecer_insumo_view(request, insumo_id):
    """Vista para sumar stock a un insumo existente."""
    if not tiene_rol(request, ['COCINERO', 'DUENO', 'ADMIN']):
        return redirect('dashboard')

    insumo = get_object_or_404(Insumo, id=insumo_id)
    try:
        cantidad_sumar = Decimal(request.POST.get('cantidad', '0'))
    except InvalidOperation:
        cantidad_sumar = Decimal('0')
    if cantidad_sumar <= 0:
        messages.error(request, 'La cantidad debe ser mayor a 0.')
    else:
        insumo.stock_actual += cantidad_sumar
        insumo.save(update_fields=['stock_actual'])
    return redirect('inventario')


@login_required
@require_POST
def eliminar_insumo_view(request, insumo_id):
    """Vista para eliminar un insumo de la bodega."""
    if not tiene_rol(request, ['COCINERO', 'DUENO', 'ADMIN']):
        return redirect('dashboard')

    insumo = get_object_or_404(Insumo, id=insumo_id)
    if RecetaBOM.objects.filter(insumo=insumo).exists():
        messages.error(request, f'"{insumo.nombre}" está en una receta y no puede eliminarse.')
    else:
        insumo.delete()
    return redirect('inventario')


def error_404_view(request, exception):
    """Vista personalizada para el manejo de errores 404 (Página no encontrada)."""
    return render(request, '404.html', status=404)
