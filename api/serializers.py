import base64
import binascii
import uuid
from decimal import Decimal

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.base import ContentFile
from django.db import models, transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from core.models import ESTADOS_KANBAN, Despacho, Insumo, Pedido, Producto, RecetaBOM, User

MAX_IMAGEN_BYTES = 5 * 1024 * 1024
FORMATOS_IMAGEN = ('image/jpeg', 'image/png', 'image/webp')


# ---------------------------------------------------------------------------
# Usuarios y JWT
# ---------------------------------------------------------------------------
class UsuarioSerializer(serializers.ModelSerializer):
    role_display = serializers.CharField(source='get_role_display', read_only=True)

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'role', 'role_display']
        read_only_fields = fields

class UsuarioAdminSerializer(serializers.ModelSerializer):
    """
    Mantenedor de usuarios (solo ADMIN).
    - La contraseña es de solo escritura: obligatoria al crear, opcional al editar.
    - Siempre se guarda con hash (create_user / set_password), nunca en texto plano.
    """
    password = serializers.CharField(write_only=True, required=False, allow_blank=True,
                                     style={'input_type': 'password'})
    role_display = serializers.CharField(source='get_role_display', read_only=True)
    es_superusuario = serializers.BooleanField(source='is_superuser', read_only=True)
    email = serializers.EmailField(required=True)

    class Meta:
        model = User
        fields = ['id', 'username', 'first_name', 'last_name', 'email', 'role', 'role_display',
                  'is_active', 'es_superusuario', 'password', 'last_login', 'date_joined']
        read_only_fields = ['last_login', 'date_joined']

    def validate_username(self, valor):
        valor = valor.strip()
        if len(valor) < 3:
            raise serializers.ValidationError('El usuario debe tener al menos 3 caracteres.')
        repetido = User.objects.filter(username__iexact=valor)
        if self.instance is not None:
            repetido = repetido.exclude(pk=self.instance.pk)
        if repetido.exists():
            raise serializers.ValidationError('Ya existe un usuario con ese nombre.')
        return valor

    def validate(self, attrs):
        password = attrs.get('password') or ''
        if self.instance is None and not password:
            raise serializers.ValidationError({'password': 'La contraseña es obligatoria al crear un usuario.'})
        if password:
            candidato = User(
                username=attrs.get('username', getattr(self.instance, 'username', '')),
                email=attrs.get('email', getattr(self.instance, 'email', '')),
                first_name=attrs.get('first_name', getattr(self.instance, 'first_name', '')),
            )
            try:
                validate_password(password, user=candidato)
            except DjangoValidationError as exc:
                raise serializers.ValidationError({'password': list(exc.messages)})

        # Reglas que evitan dejar el sistema sin administrador
        solicitante = self.context['request'].user
        if self.instance is not None:
            nuevo_rol = attrs.get('role', self.instance.role)
            activo = attrs.get('is_active', self.instance.is_active)
            if self.instance.pk == solicitante.pk and (not activo or (nuevo_rol != 'ADMIN' and not self.instance.is_superuser)):
                raise serializers.ValidationError('No puedes quitarte el rol de administrador ni desactivar tu propia cuenta.')
            era_admin = self.instance.role == 'ADMIN' or self.instance.is_superuser
            sigue_admin = (nuevo_rol == 'ADMIN' or self.instance.is_superuser) and activo
            if era_admin and not sigue_admin and admins_activos(excluir=self.instance.pk) == 0:
                raise serializers.ValidationError('Debe quedar al menos un administrador activo.')
        return attrs

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.is_superuser:  # un superusuario siempre actúa como ADMIN
            data['role'], data['role_display'] = 'ADMIN', 'Administrador'
        return data

    def create(self, validated_data):
        password = validated_data.pop('password')
        return User.objects.create_user(password=password, **validated_data)

    def update(self, instance, validated_data):
        password = validated_data.pop('password', '')
        instance = super().update(instance, validated_data)
        if password:
            instance.set_password(password)
            instance.save(update_fields=['password'])
        return instance


def admins_activos(excluir=None):
    """Cantidad de administradores activos (rol ADMIN o superusuario)."""
    qs = User.objects.filter(is_active=True).filter(models.Q(role='ADMIN') | models.Q(is_superuser=True))
    if excluir is not None:
        qs = qs.exclude(pk=excluir)
    return qs.count()

class RegistroSerializer(serializers.ModelSerializer):
    """Registro público. La contraseña se valida y se guarda con hash (set_password)."""
    password = serializers.CharField(write_only=True, min_length=8, style={'input_type': 'password'})
    role = serializers.ChoiceField(choices=User.ROLES_AUTOREGISTRO, default='VENDEDOR')
    email = serializers.EmailField(required=True)

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'password', 'role']

    def validate(self, attrs):
        usuario_temporal = User(username=attrs.get('username'), email=attrs.get('email'))
        validate_password(attrs['password'], user=usuario_temporal)
        return attrs

    def create(self, validated_data):
        # create_user llama internamente a set_password -> se guarda el hash, nunca el texto.
        return User.objects.create_user(**validated_data)


class TokenConRolSerializer(TokenObtainPairSerializer):
    """Agrega el usuario y su rol dentro del JWT y en la respuesta del login."""

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['username'] = user.username
        token['role'] = 'ADMIN' if user.is_superuser else user.role
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        data['usuario'] = UsuarioSerializer(self.user).data
        if self.user.is_superuser:
            data['usuario']['role'] = 'ADMIN'
        return data


# ---------------------------------------------------------------------------
# Inventario, productos y recetas
# ---------------------------------------------------------------------------
class InsumoSerializer(serializers.ModelSerializer):
    es_critico = serializers.BooleanField(read_only=True)

    class Meta:
        model = Insumo
        fields = ['id', 'nombre', 'unidad_medida', 'stock_actual', 'stock_critico', 'es_critico']

    def validate_nombre(self, valor):
        valor = valor.strip()
        if len(valor) < 2:
            raise serializers.ValidationError('El nombre debe tener al menos 2 caracteres.')
        return valor

    def validate_unidad_medida(self, valor):
        permitidas = ('Kg', 'Litros', 'Unidades', 'Gramos')
        if valor not in permitidas:
            raise serializers.ValidationError(f'Unidad no válida. Usa una de: {", ".join(permitidas)}.')
        return valor


class ReabastecerSerializer(serializers.Serializer):
    cantidad = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal('0.01'))


class RecetaBOMSerializer(serializers.ModelSerializer):
    insumo_nombre = serializers.CharField(source='insumo.nombre', read_only=True)
    unidad_medida = serializers.CharField(source='insumo.unidad_medida', read_only=True)

    class Meta:
        model = RecetaBOM
        fields = ['id', 'producto', 'insumo', 'insumo_nombre', 'unidad_medida', 'cantidad_necesaria']


class IngredienteEntradaSerializer(serializers.Serializer):
    """Un ingrediente de la receta al crear/editar un producto."""
    insumo = serializers.PrimaryKeyRelatedField(queryset=Insumo.objects.all())
    cantidad_necesaria = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal('0.01'))


class ProductoSerializer(serializers.ModelSerializer):
    """
    Producto del catálogo con su receta (BOM).
    - Lectura: 'ingredientes' muestra la receta con nombre y unidad de cada insumo.
    - Escritura: 'receta' = [{"insumo": 1, "cantidad_necesaria": "0.50"}, ...]
      Se guarda todo en una transacción: o se crea el producto con su receta, o nada.
    """
    ingredientes = RecetaBOMSerializer(many=True, read_only=True)
    receta = IngredienteEntradaSerializer(many=True, write_only=True, required=False)
    tiene_pedidos = serializers.SerializerMethodField()

    class Meta:
        model = Producto
        fields = ['id', 'nombre', 'descripcion', 'precio_base', 'ingredientes', 'receta', 'tiene_pedidos']

    def get_tiene_pedidos(self, obj):
        return obj.pedido_set.exists()

    def validate_nombre(self, valor):
        valor = valor.strip()
        if len(valor) < 3:
            raise serializers.ValidationError('El nombre debe tener al menos 3 caracteres.')
        repetido = Producto.objects.filter(nombre__iexact=valor)
        if self.instance is not None:
            repetido = repetido.exclude(pk=self.instance.pk)
        if repetido.exists():
            raise serializers.ValidationError('Ya existe un producto con ese nombre en el catálogo.')
        return valor

    def validate_precio_base(self, valor):
        if valor < 1000:
            raise serializers.ValidationError('El precio debe ser de al menos $1.000.')
        return valor

    def validate_receta(self, receta):
        if not receta:
            raise serializers.ValidationError('La receta debe tener al menos un ingrediente.')
        ids = [item['insumo'].id for item in receta]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError('Hay ingredientes repetidos en la receta.')
        return receta

    def validate(self, attrs):
        if self.instance is None and 'receta' not in attrs:
            raise serializers.ValidationError({'receta': 'Debes indicar los ingredientes de la receta.'})
        return attrs

    def _guardar_receta(self, producto, receta):
        RecetaBOM.objects.filter(producto=producto).delete()
        RecetaBOM.objects.bulk_create([
            RecetaBOM(producto=producto, insumo=item['insumo'], cantidad_necesaria=item['cantidad_necesaria'])
            for item in receta
        ])

    def create(self, validated_data):
        receta = validated_data.pop('receta')
        with transaction.atomic():
            producto = Producto.objects.create(**validated_data)
            self._guardar_receta(producto, receta)
        return producto

    def update(self, instance, validated_data):
        receta = validated_data.pop('receta', None)
        with transaction.atomic():
            producto = super().update(instance, validated_data)
            if receta is not None:
                # Cambiar la receta solo afecta a los pedidos futuros: el stock
                # de los pedidos ya registrados se descontó con la receta anterior.
                self._guardar_receta(producto, receta)
        return producto


# ---------------------------------------------------------------------------
# Pedidos (Kanban)
# ---------------------------------------------------------------------------
class PedidoSerializer(serializers.ModelSerializer):
    # Campos de solo lectura para mostrar nombres en vez de solo IDs
    cliente_nombre = serializers.CharField(source='cliente.username', read_only=True)
    producto_nombre = serializers.CharField(source='producto.nombre', read_only=True)
    estado_display = serializers.CharField(source='get_estado_display', read_only=True)
    despacho_id = serializers.IntegerField(source='despacho.id', read_only=True, default=None)
    # Solo se usa al crear: genera la ruta de despacho
    direccion_entrega = serializers.CharField(write_only=True, required=False, max_length=255)

    class Meta:
        model = Pedido
        fields = [
            'id', 'cliente', 'cliente_nombre', 'nombre_cliente', 'producto', 'producto_nombre',
            'detalles_diseno', 'fecha_entrega', 'estado', 'estado_display', 'creado_en',
            'despacho_id', 'direccion_entrega',
        ]
        # El cliente se asigna por token, y el estado inicial siempre es RECIBIDO
        read_only_fields = ['cliente', 'estado', 'creado_en']

    def validate_nombre_cliente(self, valor):
        if valor is not None:
            valor = valor.strip()
            if valor and len(valor) < 3:
                raise serializers.ValidationError('El nombre del cliente debe tener al menos 3 caracteres.')
        return valor

    def validate_detalles_diseno(self, valor):
        valor = valor.strip()
        if len(valor) < 5:
            raise serializers.ValidationError('Describe el diseño con al menos 5 caracteres.')
        if len(valor) > 1000:
            raise serializers.ValidationError('Máximo 1000 caracteres.')
        return valor

    def validate_fecha_entrega(self, valor):
        cambio = self.instance is None or valor != self.instance.fecha_entrega
        if cambio and valor <= timezone.now():
            raise serializers.ValidationError('La fecha de entrega debe ser futura.')
        return valor

    def validate_producto(self, valor):
        # El stock ya se descontó con la receta del producto original.
        if self.instance is not None and valor != self.instance.producto:
            raise serializers.ValidationError(
                'No se puede cambiar el producto de un pedido existente. Elimínalo y crea uno nuevo.')
        return valor

    def validate(self, attrs):
        if self.instance is None and not attrs.get('direccion_entrega', '').strip():
            raise serializers.ValidationError({'direccion_entrega': 'La dirección de entrega es obligatoria.'})
        return attrs


class KanbanSerializer(serializers.Serializer):
    estado = serializers.ChoiceField(choices=ESTADOS_KANBAN)


# ---------------------------------------------------------------------------
# Despachos
# ---------------------------------------------------------------------------
class PedidoResumenSerializer(serializers.ModelSerializer):
    producto_nombre = serializers.CharField(source='producto.nombre', read_only=True)
    estado_display = serializers.CharField(source='get_estado_display', read_only=True)

    class Meta:
        model = Pedido
        fields = ['id', 'nombre_cliente', 'producto_nombre', 'detalles_diseno',
                  'fecha_entrega', 'estado', 'estado_display']


class DespachoSerializer(serializers.ModelSerializer):
    pedido_info = PedidoResumenSerializer(source='pedido', read_only=True)
    repartidor_nombre = serializers.CharField(source='repartidor.username', read_only=True, default=None)

    class Meta:
        model = Despacho
        fields = [
            'id', 'pedido', 'pedido_info', 'repartidor', 'repartidor_nombre', 'direccion_entrega',
            'confirmacion_firma', 'foto_comprobante', 'firma_cliente', 'entregado_en',
        ]
        # La foto y la firma solo se cargan en /confirmar_entrega/
        read_only_fields = ['confirmacion_firma', 'foto_comprobante', 'firma_cliente', 'entregado_en']

    def validate_repartidor(self, valor):
        if valor is not None and valor.role != 'REPARTIDOR':
            raise serializers.ValidationError('El usuario asignado debe tener rol REPARTIDOR.')
        return valor

    def validate_direccion_entrega(self, valor):
        valor = valor.strip()
        if len(valor) < 5:
            raise serializers.ValidationError('La dirección debe tener al menos 5 caracteres.')
        return valor

    def validate_pedido(self, valor):
        if self.instance is not None and valor != self.instance.pedido:
            raise serializers.ValidationError('No se puede cambiar el pedido de un despacho.')
        return valor


class ConfirmarEntregaSerializer(serializers.Serializer):
    """Acepta foto (multipart) y/o firma dibujada en canvas (data URL base64 PNG)."""
    foto_comprobante = serializers.ImageField(required=False)
    firma_base64 = serializers.CharField(required=False, allow_blank=True)

    def validate_foto_comprobante(self, archivo):
        if archivo.size > MAX_IMAGEN_BYTES:
            raise serializers.ValidationError('La imagen no puede superar 5 MB.')
        tipo = getattr(archivo, 'content_type', None)
        if tipo and tipo not in FORMATOS_IMAGEN:
            raise serializers.ValidationError('Formato no permitido. Usa JPG, PNG o WEBP.')
        return archivo

    def validate_firma_base64(self, valor):
        if not valor:
            return None
        prefijo = 'data:image/png;base64,'
        if valor.startswith(prefijo):
            valor = valor[len(prefijo):]
        try:
            contenido = base64.b64decode(valor, validate=True)
        except (binascii.Error, ValueError):
            raise serializers.ValidationError('La firma no es un base64 válido.')
        if not contenido.startswith(b'\x89PNG\r\n\x1a\n'):
            raise serializers.ValidationError('La firma debe ser una imagen PNG.')
        if len(contenido) > MAX_IMAGEN_BYTES:
            raise serializers.ValidationError('La firma es demasiado grande.')
        return ContentFile(contenido, name=f'firma_{uuid.uuid4().hex}.png')

    def validate(self, attrs):
        if not attrs.get('foto_comprobante') and not attrs.get('firma_base64'):
            raise serializers.ValidationError(
                'Es obligatorio adjuntar la foto_comprobante o la firma del cliente para cerrar el despacho.')
        return attrs
