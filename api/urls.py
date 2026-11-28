from django.urls import include, path, re_path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from . import views



class RouterBarraOpcional(DefaultRouter):
    """Acepta /api/pedidos y /api/pedidos/ (API Gateway puede quitar la barra final)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.trailing_slash = '/?'


router = RouterBarraOpcional()
router.register(r'pedidos', views.PedidoViewSet, basename='pedido')
router.register(r'insumos', views.InsumoViewSet, basename='insumo')
router.register(r'productos', views.ProductoViewSet, basename='producto')
router.register(r'recetas', views.RecetaBOMViewSet, basename='receta')
router.register(r'despachos', views.DespachoViewSet, basename='despacho')
router.register(r'usuarios', views.UsuarioViewSet, basename='usuario')

urlpatterns = [
    # JWT
    re_path(r'^token/?$', views.LoginView.as_view(), name='token_obtain_pair'),
    re_path(r'^token/refresh/?$', TokenRefreshView.as_view(), name='token_refresh'),
    re_path(r'^auth/registro/?$', views.RegistroView.as_view(), name='registro_api'),
    re_path(r'^auth/me/?$', views.PerfilView.as_view(), name='perfil_api'),
    re_path(r'^auth/logout/?$', views.LogoutView.as_view(), name='logout_api'),
    # Utilidades
    re_path(r'^health/?$', views.health_view, name='health'),
    re_path(r'^recursos/?$', views.recursos_view, name='recursos'),
    # CRUD
    path('', include(router.urls)),
]
