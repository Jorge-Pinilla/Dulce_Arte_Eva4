# config/urls.py
from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve
from drf_yasg import openapi
from drf_yasg.views import get_schema_view
from rest_framework import permissions

from core.views import (
    dashboard_view,
    kanban_view,
    inventario_view,
    despachos_view,
    crear_pedido_view,
    eliminar_pedido_view,
    agregar_insumo_view,
    reabastecer_insumo_view,
    eliminar_insumo_view,
    completar_despacho_view,
    crear_despacho_manual_view,
    login_view,       # <-- Vista de inicio de sesión
    registro_view,    # <-- Vista de registro
    logout_view       # <-- Vista de cierre de sesión
)

handler404 = 'core.views.error_404_view'

schema_view = get_schema_view(
    openapi.Info(
        title="Dulce Arte API",
        default_version='v2',
        description=(
            "API REST de la pastelería Dulce Arte: pedidos (Kanban), inventario BOM, "
            "productos, recetas y despachos. Autenticación JWT: usa POST /api/token/ y luego "
            "Authorize con 'Bearer <access>'."
        ),
    ),
    public=True,
    permission_classes=(permissions.AllowAny,),
)

urlpatterns = [
    path('admin/', admin.site.urls),

    # API REST (JWT) -> expuesta hacia internet a través de Amazon API Gateway
    path('api/', include('api.urls')),
    path('api/docs/', schema_view.with_ui('swagger', cache_timeout=0), name='schema-swagger-ui'),

    # Autenticación y Registro (vistas web de la Eva 3)
    path('login/', login_view, name='login'),
    path('registro/', registro_view, name='registro'),
    path('logout/', logout_view, name='logout'),

    # Rutas Web
    path('', dashboard_view, name='dashboard'),
    path('kanban/', kanban_view, name='kanban'),
    path('inventario/', inventario_view, name='inventario'),
    path('despachos/', despachos_view, name='despachos'),
    path('pedidos/nuevo/', crear_pedido_view, name='crear_pedido'),
    path('pedidos/<int:pedido_id>/eliminar/', eliminar_pedido_view, name='eliminar_pedido'),

    # Rutas de Inventario
    path('inventario/agregar/', agregar_insumo_view, name='agregar_insumo'),
    path('inventario/<int:insumo_id>/reabastecer/', reabastecer_insumo_view, name='reabastecer_insumo'),
    path('inventario/<int:insumo_id>/eliminar/', eliminar_insumo_view, name='eliminar_insumo'),

    # Rutas de Despacho
    path('despachos/<int:despacho_id>/completar/', completar_despacho_view, name='completar_despacho'),
    path('despachos/crear_manual/', crear_despacho_manual_view, name='crear_despacho_manual'),
]

# Sin S3 (desarrollo local) Django sirve estáticos y media. Con USE_S3=True los
# archivos salen directamente desde el bucket mediante URLs prefirmadas.
if not settings.USE_S3:
    urlpatterns += [
        re_path(r'^static/(?P<path>.*)$', serve, {'document_root': settings.STATIC_ROOT}),
        re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}),
    ]
