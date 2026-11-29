import logging

from django.db import transaction
from django.db.models import Q
from django.templatetags.static import static
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes, throttle_classes
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from core.models import Despacho, Insumo, Pedido, Producto, RecetaBOM, User
from core import servicios

from .permissions import GESTION, TODOS, PermisoPorRol, rol_de
from .serializers import (
    ConfirmarEntregaSerializer, DespachoSerializer, InsumoSerializer, KanbanSerializer,
    PedidoSerializer, ProductoSerializer, ReabastecerSerializer, RecetaBOMSerializer,
    RegistroSerializer, TokenConRolSerializer, UsuarioAdminSerializer, UsuarioSerializer,
    admins_activos,
)

logger = logging.getLogger('dulcearte')


# ---------------------------------------------------------------------------
# Autenticación (JWT)
# ---------------------------------------------------------------------------
class LoginView(TokenObtainPairView):
    """POST /api/token/ -> access + refresh + datos del usuario. Limitado contra fuerza bruta."""
    serializer_class = TokenConRolSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'


class RegistroView(APIView):
    """POST /api/auth/registro/ -> crea un usuario (roles operativos únicamente)."""
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'

    def post(self, request):
        serializer = RegistroSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        usuario = serializer.save()
        logger.info('Usuario registrado: %s (%s)', usuario.username, usuario.role)
        return Response(UsuarioSerializer(usuario).data, status=status.HTTP_201_CREATED)


class PerfilView(APIView):
    """GET /api/auth/me/ -> datos del usuario dueño del token."""

    def get(self, request):
        data = UsuarioSerializer(request.user).data
        data['role'] = rol_de(request.user)
        return Response(data)


class LogoutView(APIView):
    """POST /api/auth/logout/ {"refresh": "..."} -> invalida el refresh token (blacklist)."""

    def post(self, request):
        token = request.data.get('refresh')
        if not token:
            return Response({'error': 'Debes enviar el refresh token.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            RefreshToken(token).blacklist()
        except TokenError:
            return Response({'error': 'Token inválido o ya expirado.'}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_205_RESET_CONTENT)


@api_view(['GET'])
@permission_classes([AllowAny])
@throttle_classes([])
def health_view(request):
    """GET /api/health/ -> usado por API Gateway / monitoreo para saber si el backend responde."""
    return Response({'status': 'ok', 'servicio': 'dulcearte-api'})


@api_view(['GET'])
def recursos_view(request):
    """GET /api/recursos/ -> URLs de recursos estáticos en S3 (prefirmadas si USE_S3=True)."""
    url = static('core/nuevo_banner.png')
    if not url.startswith('http'):
        url = request.build_absolute_uri(url)
    return Response({'banner': url})


# ---------------------------------------------------------------------------
# Pedidos y Kanban
# ---------------------------------------------------------------------------
class PedidoViewSet(viewsets.ModelViewSet):
    serializer_class = PedidoSerializer
    permission_classes = [IsAuthenticated, PermisoPorRol]
    roles_lectura = ('VENDEDOR', 'COCINERO', 'DUENO', 'ADMIN')
    roles_escritura = ('VENDEDOR', 'DUENO', 'ADMIN')
    roles_borrado = ('COCINERO', 'DUENO', 'ADMIN')
    roles_por_accion = {'actualizar_kanban': ('COCINERO', 'DUENO', 'ADMIN')}
    filterset_fields = ['estado', 'producto']
    search_fields = ['nombre_cliente', 'detalles_diseno', 'producto__nombre']
    ordering_fields = ['fecha_entrega', 'creado_en', 'id']

    def get_queryset(self):
        return (Pedido.objects.select_related('producto', 'cliente', 'despacho')
                .order_by('fecha_entrega'))

    def perform_create(self, serializer):
        """
        LÓGICA BOM (Bill of Materials):
        Al registrar un pedido, se descuentan automáticamente los insumos.
        Si falta stock de cualquier insumo, se rechaza (400) y no se descuenta nada.
        """
        datos = serializer.validated_data
        try:
            pedido = servicios.crear_pedido_con_despacho(
                usuario=self.request.user,
                producto=datos['producto'],
                detalles_diseno=datos['detalles_diseno'],
                fecha_entrega=datos['fecha_entrega'],
                nombre_cliente=datos.get('nombre_cliente'),
                direccion_entrega=datos.get('direccion_entrega'),
            )
        except servicios.StockInsuficiente as exc:
            raise ValidationError({'stock': str(exc), 'faltantes': exc.faltantes})
        serializer.instance = pedido
        logger.info('Pedido #%s creado por %s', pedido.id, self.request.user.username)

    def perform_destroy(self, instance):
        servicios.eliminar_pedido(instance)

    @action(detail=True, methods=['patch'])
    def actualizar_kanban(self, request, pk=None):
        """
        Mueve la tarjeta en el Kanban.
        Ej: PATCH /api/pedidos/1/actualizar_kanban/ {"estado": "HORNEADO"}
        """
        pedido = self.get_object()
        serializer = KanbanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        nuevo_estado = serializer.validated_data['estado']

        if nuevo_estado == 'DESPACHADO':
            return Response(
                {'error': 'El estado DESPACHADO solo se asigna al confirmar la entrega.'},
                status=status.HTTP_400_BAD_REQUEST)
        if pedido.estado == 'DESPACHADO':
            return Response({'error': 'El pedido ya fue entregado.'}, status=status.HTTP_400_BAD_REQUEST)

        pedido.estado = nuevo_estado
        pedido.save(update_fields=['estado'])
        return Response(PedidoSerializer(pedido, context={'request': request}).data)


# ---------------------------------------------------------------------------
# Inventario, productos y recetas
# ---------------------------------------------------------------------------
class InsumoViewSet(viewsets.ModelViewSet):
    queryset = Insumo.objects.all()
    serializer_class = InsumoSerializer
    permission_classes = [IsAuthenticated, PermisoPorRol]
    roles_lectura = ('COCINERO', 'DUENO', 'ADMIN')
    roles_escritura = ('COCINERO', 'DUENO', 'ADMIN')
    roles_borrado = ('COCINERO', 'DUENO', 'ADMIN')
    search_fields = ['nombre']
    ordering_fields = ['nombre', 'stock_actual']

    @action(detail=True, methods=['post'])
    def reabastecer(self, request, pk=None):
        """POST /api/insumos/{id}/reabastecer/ {"cantidad": 5}"""
        serializer = ReabastecerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            insumo = Insumo.objects.select_for_update().get(pk=self.get_object().pk)
            insumo.stock_actual += serializer.validated_data['cantidad']
            insumo.save(update_fields=['stock_actual'])
        return Response(InsumoSerializer(insumo).data)

    def destroy(self, request, *args, **kwargs):
        insumo = self.get_object()
        if RecetaBOM.objects.filter(insumo=insumo).exists():
            return Response(
                {'error': 'El insumo está en una o más recetas. Quítalo de las recetas antes de eliminarlo.'},
                status=status.HTTP_409_CONFLICT)
        return super().destroy(request, *args, **kwargs)


class ProductoViewSet(viewsets.ModelViewSet):
    """Catálogo de tortas con su receta BOM. Crear y editar: Cocinero, Dueño y Admin."""
    queryset = Producto.objects.prefetch_related('ingredientes__insumo')
    serializer_class = ProductoSerializer
    permission_classes = [IsAuthenticated, PermisoPorRol]
    roles_lectura = TODOS
    roles_escritura = ('COCINERO', 'DUENO', 'ADMIN')
    roles_borrado = GESTION
    search_fields = ['nombre']

    def destroy(self, request, *args, **kwargs):
        producto = self.get_object()
        if producto.pedido_set.exists():
            return Response({'error': 'El producto tiene pedidos asociados y no puede eliminarse.'},
                            status=status.HTTP_409_CONFLICT)
        return super().destroy(request, *args, **kwargs)


class RecetaBOMViewSet(viewsets.ModelViewSet):
    queryset = RecetaBOM.objects.select_related('insumo', 'producto')
    serializer_class = RecetaBOMSerializer
    permission_classes = [IsAuthenticated, PermisoPorRol]
    roles_lectura = ('VENDEDOR', 'COCINERO', 'DUENO', 'ADMIN')
    roles_escritura = ('COCINERO', 'DUENO', 'ADMIN')
    roles_borrado = ('COCINERO', 'DUENO', 'ADMIN')
    filterset_fields = ['producto', 'insumo']


class UsuarioViewSet(viewsets.ModelViewSet):
    """
    Mantenedor de usuarios: crear, editar, desactivar y eliminar (solo ADMIN).
    El Dueño solo puede LISTAR repartidores, para asignar despachos.
    """
    serializer_class = UsuarioAdminSerializer
    permission_classes = [IsAuthenticated, PermisoPorRol]
    roles_lectura = GESTION
    roles_escritura = ('ADMIN',)
    roles_borrado = ('ADMIN',)
    filterset_fields = ['role', 'is_active']
    search_fields = ['username', 'email', 'first_name', 'last_name']
    ordering_fields = ['username', 'date_joined', 'last_login']

    def get_queryset(self):
        qs = User.objects.order_by('username')
        if rol_de(self.request.user) != 'ADMIN':
            # Dueño: solo repartidores activos (para el selector de despachos)
            qs = qs.filter(role='REPARTIDOR', is_active=True)
        return qs

    def perform_create(self, serializer):
        usuario = serializer.save()
        logger.info('Usuario %s (%s) creado por %s', usuario.username, usuario.role, self.request.user.username)

    def perform_update(self, serializer):
        usuario = serializer.save()
        logger.info('Usuario %s actualizado por %s', usuario.username, self.request.user.username)

    def destroy(self, request, *args, **kwargs):
        usuario = self.get_object()
        if usuario.pk == request.user.pk:
            return Response({'error': 'No puedes eliminar tu propia cuenta.'}, status=status.HTTP_400_BAD_REQUEST)
        if usuario.is_superuser:
            return Response({'error': 'Un superusuario solo se elimina desde el panel /admin/.'},
                            status=status.HTTP_400_BAD_REQUEST)
        if usuario.role == 'ADMIN' and admins_activos(excluir=usuario.pk) == 0:
            return Response({'error': 'Debe quedar al menos un administrador activo.'},
                            status=status.HTTP_400_BAD_REQUEST)
        if usuario.pedidos.exists():
            # Pedido.cliente usa CASCADE: borrar al usuario borraría sus pedidos.
            return Response({'error': 'El usuario tiene pedidos registrados. Desactívalo en lugar de eliminarlo.'},
                            status=status.HTTP_409_CONFLICT)
        logger.info('Usuario %s eliminado por %s', usuario.username, request.user.username)
        return super().destroy(request, *args, **kwargs)


# ---------------------------------------------------------------------------
# Despachos
# ---------------------------------------------------------------------------
class DespachoViewSet(viewsets.ModelViewSet):
    serializer_class = DespachoSerializer
    permission_classes = [IsAuthenticated, PermisoPorRol]
    roles_lectura = ('REPARTIDOR', 'DUENO', 'ADMIN')
    roles_escritura = GESTION
    roles_borrado = GESTION
    roles_por_accion = {'confirmar_entrega': ('REPARTIDOR', 'DUENO', 'ADMIN')}
    filterset_fields = ['confirmacion_firma', 'pedido__estado', 'repartidor']

    # JSON para crear/editar y multipart para subir la foto del comprobante
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_queryset(self):
        qs = Despacho.objects.select_related('pedido__producto', 'repartidor').order_by('pedido__fecha_entrega')
        if getattr(self, 'swagger_fake_view', False):   # generación de la documentación Swagger
            return qs.none()
        # Autorización a nivel de objeto: un repartidor solo ve sus rutas o las no asignadas.
        if rol_de(self.request.user) == 'REPARTIDOR':
            qs = qs.filter(Q(repartidor=self.request.user) | Q(repartidor__isnull=True))
        return qs

    @action(detail=True, methods=['patch'])
    def confirmar_entrega(self, request, pk=None):
        """
        Sube la foto del comprobante y/o la firma y marca el pedido como DESPACHADO.
        multipart: foto_comprobante=<archivo>   |   JSON: {"firma_base64": "data:image/png;base64,..."}
        """
        despacho = self.get_object()
        serializer = ConfirmarEntregaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            servicios.confirmar_entrega(
                despacho, request.user,
                foto=serializer.validated_data.get('foto_comprobante'),
                firma=serializer.validated_data.get('firma_base64'),
            )
        except servicios.OperacionNoPermitida as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        logger.info('Despacho #%s confirmado por %s', despacho.id, request.user.username)
        return Response({
            'mensaje': 'Despacho confirmado exitosamente. Kanban actualizado.',
            'despacho': DespachoSerializer(despacho, context={'request': request}).data,
            'pedido_estado': despacho.pedido.estado,
        }, status=status.HTTP_200_OK)
