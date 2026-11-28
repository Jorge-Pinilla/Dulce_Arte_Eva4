"""
Evidencia de la Actividad 3: muestra cómo quedó guardada la contraseña de un usuario.

    python manage.py ver_hash_password jorge123

Salida esperada (ejemplo PBKDF2):
    algoritmo   : pbkdf2_sha256
    iteraciones : 1_500_000 (depende de la versión de Django)
    salt        : 8Yv3...   (aleatorio, distinto por usuario)
    hash        : 3k9F...   (base64 del resultado)
"""
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import identify_hasher
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Muestra el formato con que Django almacena la contraseña de un usuario (sin revelarla).'

    def add_arguments(self, parser):
        parser.add_argument('username')

    def handle(self, *args, **opciones):
        User = get_user_model()
        try:
            usuario = User.objects.get(username=opciones['username'])
        except User.DoesNotExist:
            raise CommandError('El usuario no existe.')

        guardado = usuario.password
        hasher = identify_hasher(guardado)
        detalle = hasher.safe_summary(guardado)

        self.stdout.write(self.style.MIGRATE_HEADING(f'Usuario: {usuario.username}'))
        self.stdout.write(f'Valor en la columna core_user.password:\n  {guardado}\n')
        for clave, valor in detalle.items():
            self.stdout.write(f'  {clave:<12}: {valor}')
        self.stdout.write(self.style.SUCCESS(
            '\nLa contraseña NO está en texto plano: se guarda algoritmo$parámetros$salt$hash. '
            'Para verificar un login, Django vuelve a calcular el hash con el mismo salt y compara.'))
