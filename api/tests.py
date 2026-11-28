"""
Pruebas de la API (evidencia para P1, P4 y Actividad 3).

Ejecutar en local sin PostgreSQL:
    DB_ENGINE=sqlite DJANGO_DEBUG=true python manage.py test api
"""
import base64
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.hashers import check_password, identify_hasher
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from core.models import Despacho, Insumo, Pedido, Producto, RecetaBOM, User

PASSWORD = 'ClaveSegura#2026'
PNG_1PX = base64.b64encode(base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII='
)).decode()

SIN_THROTTLE = {
    'DEFAULT_AUTHENTICATION_CLASSES': ('rest_framework_simplejwt.authentication.JWTAuthentication',),
    'DEFAULT_PERMISSION_CLASSES': ('rest_framework.permissions.IsAuthenticated',),
    'DEFAULT_FILTER_BACKENDS': ('django_filters.rest_framework.DjangoFilterBackend',),
    'DEFAULT_THROTTLE_CLASSES': (),
    'DEFAULT_THROTTLE_RATES': {'anon': None, 'user': None, 'login': None},
    'EXCEPTION_HANDLER': 'api.exceptions.manejador_excepciones',
}


@override_settings(REST_FRAMEWORK=SIN_THROTTLE)
class BaseAPITest(APITestCase):
    def setUp(self):
        cache.clear()
        self.usuarios = {
            rol: User.objects.create_user(username=f'{rol.lower()}_t', password=PASSWORD, role=rol,
                                          email=f'{rol.lower()}@test.cl')
            for rol in ('ADMIN', 'DUENO', 'VENDEDOR', 'COCINERO', 'REPARTIDOR')
        }
        self.harina = Insumo.objects.create(nombre='Harina', unidad_medida='Kg',
                                            stock_actual=Decimal('1.00'), stock_critico=Decimal('0.20'))
        self.huevos = Insumo.objects.create(nombre='Huevos', unidad_medida='Unidades',
                                            stock_actual=Decimal('8.00'), stock_critico=Decimal('2.00'))
        self.torta = Producto.objects.create(nombre='Torta Test', precio_base=19990)
        RecetaBOM.objects.create(producto=self.torta, insumo=self.harina, cantidad_necesaria=Decimal('0.40'))
        RecetaBOM.objects.create(producto=self.torta, insumo=self.huevos, cantidad_necesaria=Decimal('4.00'))

    def login(self, rol):
        resp = self.client.post('/api/token/', {'username': f'{rol.lower()}_t', 'password': PASSWORD},
                                format='json')
        self.assertEqual(resp.status_code, 200, resp.content)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {resp.data['access']}")
        return resp

    def datos_pedido(self, **extra):
        datos = {
            'producto': self.torta.id,
            'nombre_cliente': 'María González',
            'detalles_diseno': 'Feliz cumpleaños en fondant',
            'fecha_entrega': (timezone.now() + timedelta(days=2)).isoformat(),
            'direccion_entrega': 'Av. Alemania 0123, Temuco',
        }
        datos.update(extra)
        return datos


class SeguridadContrasenasTest(BaseAPITest):
    def test_password_no_se_guarda_en_texto_plano(self):
        usuario = self.usuarios['VENDEDOR']
        self.assertNotEqual(usuario.password, PASSWORD)
        self.assertNotIn(PASSWORD, usuario.password)
        hasher = identify_hasher(usuario.password)
        self.assertIn(hasher.algorithm, ('argon2', 'pbkdf2_sha256'))
        self.assertTrue(check_password(PASSWORD, usuario.password))

    def test_mismo_password_distinto_hash_por_salt(self):
        a = User.objects.create_user(username='a1', password=PASSWORD)
        b = User.objects.create_user(username='b1', password=PASSWORD)
        self.assertNotEqual(a.password, b.password)

    def test_registro_no_permite_rol_admin(self):
        resp = self.client.post('/api/auth/registro/', {
            'username': 'intruso', 'email': 'x@x.cl', 'password': PASSWORD, 'role': 'ADMIN'}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(User.objects.filter(username='intruso').exists())

    def test_registro_rechaza_password_debil(self):
        resp = self.client.post('/api/auth/registro/', {
            'username': 'nuevo', 'email': 'n@n.cl', 'password': '12345678', 'role': 'VENDEDOR'}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_registro_valido_devuelve_201_sin_password(self):
        resp = self.client.post('/api/auth/registro/', {
            'username': 'nuevo', 'email': 'n@n.cl', 'password': PASSWORD, 'role': 'COCINERO'}, format='json')
        self.assertEqual(resp.status_code, 201)
        self.assertNotIn('password', resp.data)


class JWTTest(BaseAPITest):
    def test_sin_token_responde_401(self):
        self.assertEqual(self.client.get('/api/pedidos/').status_code, 401)

    def test_token_invalido_responde_401(self):
        self.client.credentials(HTTP_AUTHORIZATION='Bearer token.falso.123')
        self.assertEqual(self.client.get('/api/pedidos/').status_code, 401)

    def test_login_entrega_tokens_y_rol(self):
        resp = self.login('COCINERO')
        self.assertIn('access', resp.data)
        self.assertIn('refresh', resp.data)
        self.assertEqual(resp.data['usuario']['role'], 'COCINERO')

    def test_login_incorrecto_401(self):
        resp = self.client.post('/api/token/', {'username': 'vendedor_t', 'password': 'mala'}, format='json')
        self.assertEqual(resp.status_code, 401)

    def test_logout_invalida_refresh(self):
        resp = self.login('VENDEDOR')
        refresh = resp.data['refresh']
        self.assertEqual(self.client.post('/api/auth/logout/', {'refresh': refresh}, format='json').status_code, 205)
        resp = self.client.post('/api/token/refresh/', {'refresh': refresh}, format='json')
        self.assertEqual(resp.status_code, 401)

    def test_health_es_publico(self):
        self.assertEqual(self.client.get('/api/health/').status_code, 200)


class AutorizacionPorRolTest(BaseAPITest):
    def test_repartidor_no_ve_inventario(self):
        self.login('REPARTIDOR')
        self.assertEqual(self.client.get('/api/insumos/').status_code, 403)

    def test_vendedor_no_mueve_kanban(self):
        pedido = Pedido.objects.create(cliente=self.usuarios['VENDEDOR'], producto=self.torta,
                                       detalles_diseno='x' * 10, fecha_entrega=timezone.now() + timedelta(days=1))
        self.login('VENDEDOR')
        resp = self.client.patch(f'/api/pedidos/{pedido.id}/actualizar_kanban/', {'estado': 'HORNEADO'},
                                 format='json')
        self.assertEqual(resp.status_code, 403)

    def test_vendedor_y_repartidor_no_crean_productos(self):
        for rol in ('VENDEDOR', 'REPARTIDOR'):
            self.login(rol)
            resp = self.client.post('/api/productos/', {
                'nombre': 'Nueva', 'precio_base': 10000,
                'receta': [{'insumo': self.harina.id, 'cantidad_necesaria': '0.10'}]}, format='json')
            self.assertEqual(resp.status_code, 403)

    def test_superusuario_tiene_acceso_total(self):
        User.objects.create_superuser(username='root', password=PASSWORD, email='r@r.cl')
        resp = self.client.post('/api/token/', {'username': 'root', 'password': PASSWORD}, format='json')
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {resp.data['access']}")
        self.assertEqual(self.client.get('/api/insumos/').status_code, 200)


class CRUDInsumosTest(BaseAPITest):
    def test_crud_completo(self):
        self.login('COCINERO')
        resp = self.client.post('/api/insumos/', {'nombre': 'Cacao', 'unidad_medida': 'Kg',
                                                  'stock_actual': '3.00', 'stock_critico': '0.50'}, format='json')
        self.assertEqual(resp.status_code, 201)
        insumo_id = resp.data['id']

        self.assertEqual(self.client.get(f'/api/insumos/{insumo_id}/').status_code, 200)

        resp = self.client.put(f'/api/insumos/{insumo_id}/', {'nombre': 'Cacao Amargo', 'unidad_medida': 'Kg',
                                                               'stock_actual': '4.00', 'stock_critico': '1.00'},
                               format='json')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['nombre'], 'Cacao Amargo')

        resp = self.client.patch(f'/api/insumos/{insumo_id}/', {'stock_critico': '0.80'}, format='json')
        self.assertEqual(resp.status_code, 200)

        resp = self.client.post(f'/api/insumos/{insumo_id}/reabastecer/', {'cantidad': '2'}, format='json')
        self.assertEqual(Decimal(resp.data['stock_actual']), Decimal('6.00'))

        self.assertEqual(self.client.delete(f'/api/insumos/{insumo_id}/').status_code, 204)
        self.assertFalse(Insumo.objects.filter(id=insumo_id).exists())

    def test_validaciones(self):
        self.login('COCINERO')
        resp = self.client.post('/api/insumos/', {'nombre': 'X', 'unidad_medida': 'Toneladas',
                                                  'stock_actual': '-1', 'stock_critico': '0'}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('nombre', resp.data)
        self.assertIn('unidad_medida', resp.data)
        self.assertIn('stock_actual', resp.data)

    def test_no_elimina_insumo_usado_en_receta(self):
        self.login('COCINERO')
        self.assertEqual(self.client.delete(f'/api/insumos/{self.harina.id}/').status_code, 409)


class PedidosBOMTest(BaseAPITest):
    def test_crear_pedido_descuenta_stock_y_crea_despacho(self):
        self.login('VENDEDOR')
        resp = self.client.post('/api/pedidos/', self.datos_pedido(), format='json')
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(resp.data['estado'], 'RECIBIDO')
        self.assertIsNotNone(resp.data['despacho_id'])
        self.harina.refresh_from_db(); self.huevos.refresh_from_db()
        self.assertEqual(self.harina.stock_actual, Decimal('0.60'))
        self.assertEqual(self.huevos.stock_actual, Decimal('4.00'))
        self.assertTrue(Despacho.objects.filter(pedido_id=resp.data['id']).exists())

    def test_stock_insuficiente_rechaza_sin_descontar(self):
        self.login('VENDEDOR')
        self.client.post('/api/pedidos/', self.datos_pedido(), format='json')
        self.client.post('/api/pedidos/', self.datos_pedido(), format='json')
        resp = self.client.post('/api/pedidos/', self.datos_pedido(), format='json')  # 3a: no alcanza harina
        self.assertEqual(resp.status_code, 400)
        self.assertIn('stock', resp.data)
        self.harina.refresh_from_db(); self.huevos.refresh_from_db()
        self.assertEqual(self.harina.stock_actual, Decimal('0.20'))
        self.assertEqual(self.huevos.stock_actual, Decimal('0.00'))
        self.assertEqual(Pedido.objects.count(), 2)

    def test_fecha_pasada_y_sin_direccion(self):
        self.login('VENDEDOR')
        datos = self.datos_pedido(fecha_entrega=(timezone.now() - timedelta(days=1)).isoformat())
        datos.pop('direccion_entrega')
        resp = self.client.post('/api/pedidos/', datos, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('fecha_entrega', resp.data)

    def test_eliminar_pedido_recibido_devuelve_insumos(self):
        self.login('DUENO')
        pedido_id = self.client.post('/api/pedidos/', self.datos_pedido(), format='json').data['id']
        self.assertEqual(self.client.delete(f'/api/pedidos/{pedido_id}/').status_code, 204)
        self.harina.refresh_from_db()
        self.assertEqual(self.harina.stock_actual, Decimal('1.00'))

    def test_flujo_kanban_y_entrega_con_firma(self):
        self.login('VENDEDOR')
        pedido = self.client.post('/api/pedidos/', self.datos_pedido(), format='json').data

        self.login('COCINERO')
        resp = self.client.patch(f"/api/pedidos/{pedido['id']}/actualizar_kanban/", {'estado': 'INVENTADO'},
                                 format='json')
        self.assertEqual(resp.status_code, 400)
        resp = self.client.patch(f"/api/pedidos/{pedido['id']}/actualizar_kanban/", {'estado': 'LISTO'},
                                 format='json')
        self.assertEqual(resp.status_code, 200)

        self.login('REPARTIDOR')
        url = f"/api/despachos/{pedido['despacho_id']}/confirmar_entrega/"
        self.assertEqual(self.client.patch(url, {}, format='json').status_code, 400)  # sin foto ni firma
        resp = self.client.patch(url, {'firma_base64': f'data:image/png;base64,{PNG_1PX}'}, format='json')
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.data['pedido_estado'], 'DESPACHADO')
        despacho = Despacho.objects.get(id=pedido['despacho_id'])
        self.assertTrue(despacho.confirmacion_firma)
        self.assertEqual(despacho.repartidor, self.usuarios['REPARTIDOR'])
        # No se puede confirmar dos veces
        resp = self.client.patch(url, {'firma_base64': f'data:image/png;base64,{PNG_1PX}'}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_repartidor_no_ve_despacho_de_otro(self):
        otro = User.objects.create_user(username='otro_rep', password=PASSWORD, role='REPARTIDOR')
        pedido = Pedido.objects.create(cliente=self.usuarios['VENDEDOR'], producto=self.torta,
                                       detalles_diseno='diseño', fecha_entrega=timezone.now() + timedelta(days=1),
                                       estado='LISTO')
        despacho = Despacho.objects.create(pedido=pedido, repartidor=otro, direccion_entrega='Calle 123')
        self.login('REPARTIDOR')
        self.assertEqual(self.client.get(f'/api/despachos/{despacho.id}/').status_code, 404)


class APIGatewayMiddlewareTest(BaseAPITest):
    def test_sin_header_del_gateway_responde_403(self):
        from unittest import mock
        with mock.patch.dict('os.environ', {'API_GATEWAY_SECRET': 'secreto-de-prueba'}):
            from django.test import Client
            cliente = Client()  # instancia nueva: el middleware lee la variable al iniciar
            self.assertEqual(cliente.get('/api/health/').status_code, 403)
            self.assertEqual(cliente.get('/api/health/', HTTP_X_ORIGIN_VERIFY='otro').status_code, 403)
            self.assertEqual(cliente.get('/api/health/', HTTP_X_ORIGIN_VERIFY='secreto-de-prueba').status_code, 200)


class SinBarraFinalTest(BaseAPITest):
    def test_rutas_funcionan_con_y_sin_barra_final(self):
        resp = self.client.post('/api/token', {'username': 'cocinero_t', 'password': PASSWORD}, format='json')
        self.assertEqual(resp.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {resp.data['access']}")
        self.assertEqual(self.client.get('/api/insumos').status_code, 200)
        self.assertEqual(self.client.get(f'/api/insumos/{self.harina.id}').status_code, 200)
        self.assertEqual(self.client.get('/api/health').status_code, 200)


class CatalogoTest(BaseAPITest):
    def receta(self):
        return [
            {'insumo': self.harina.id, 'cantidad_necesaria': '0.30'},
            {'insumo': self.huevos.id, 'cantidad_necesaria': '2'},
        ]

    def test_cocinero_crea_torta_con_receta(self):
        self.login('COCINERO')
        resp = self.client.post('/api/productos/', {
            'nombre': 'Torta Selva Negra', 'descripcion': 'Con guindas', 'precio_base': 24990,
            'receta': self.receta()}, format='json')
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(len(resp.data['ingredientes']), 2)
        self.assertNotIn('receta', resp.data)
        producto = Producto.objects.get(nombre='Torta Selva Negra')
        self.assertEqual(producto.ingredientes.count(), 2)

    def test_nueva_torta_descuenta_su_receta_al_venderla(self):
        self.login('ADMIN')
        producto_id = self.client.post('/api/productos/', {
            'nombre': 'Torta Nueva', 'precio_base': 15000, 'receta': self.receta()}, format='json').data['id']
        self.login('VENDEDOR')
        resp = self.client.post('/api/pedidos/', self.datos_pedido(producto=producto_id), format='json')
        self.assertEqual(resp.status_code, 201, resp.content)
        self.harina.refresh_from_db(); self.huevos.refresh_from_db()
        self.assertEqual(self.harina.stock_actual, Decimal('0.70'))
        self.assertEqual(self.huevos.stock_actual, Decimal('6.00'))

    def test_validaciones_del_catalogo(self):
        self.login('COCINERO')
        sin_receta = self.client.post('/api/productos/', {'nombre': 'Sin receta', 'precio_base': 9990}, format='json')
        self.assertEqual(sin_receta.status_code, 400)
        self.assertIn('receta', sin_receta.data)

        repetidos = self.client.post('/api/productos/', {
            'nombre': 'Repetidos', 'precio_base': 9990,
            'receta': [{'insumo': self.harina.id, 'cantidad_necesaria': '1'},
                       {'insumo': self.harina.id, 'cantidad_necesaria': '2'}]}, format='json')
        self.assertEqual(repetidos.status_code, 400)

        nombre_duplicado = self.client.post('/api/productos/', {
            'nombre': 'torta test', 'precio_base': 9990, 'receta': self.receta()}, format='json')
        self.assertEqual(nombre_duplicado.status_code, 400)
        self.assertIn('nombre', nombre_duplicado.data)

        precio_bajo = self.client.post('/api/productos/', {
            'nombre': 'Barata', 'precio_base': 10, 'receta': self.receta()}, format='json')
        self.assertEqual(precio_bajo.status_code, 400)
        self.assertEqual(Producto.objects.count(), 1)

    def test_editar_receta_reemplaza_ingredientes(self):
        self.login('COCINERO')
        resp = self.client.patch(f'/api/productos/{self.torta.id}/', {
            'precio_base': 21990,
            'receta': [{'insumo': self.huevos.id, 'cantidad_necesaria': '3'}]}, format='json')
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.data['precio_base'], 21990)
        self.assertEqual([i['insumo'] for i in resp.data['ingredientes']], [self.huevos.id])

    def test_solo_gestion_elimina_y_no_si_tiene_pedidos(self):
        self.login('COCINERO')
        self.assertEqual(self.client.delete(f'/api/productos/{self.torta.id}/').status_code, 403)
        Pedido.objects.create(cliente=self.usuarios['VENDEDOR'], producto=self.torta,
                              detalles_diseno='diseño', fecha_entrega=timezone.now() + timedelta(days=1))
        self.login('DUENO')
        self.assertEqual(self.client.delete(f'/api/productos/{self.torta.id}/').status_code, 409)
