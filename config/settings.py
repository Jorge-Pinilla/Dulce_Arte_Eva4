"""
Configuración de Django para Dulce Arte (Evaluación 4).

Cambios respecto a la Eva 3:
- Ninguna credencial queda escrita en el código: todo se lee desde variables de
  entorno (archivo .env en la EC2, cargado por systemd). Ver .env.example.
- Base de datos en Amazon RDS (PostgreSQL) con conexión TLS (sslmode).
- Archivos estáticos y de media en Amazon S3 (django-storages) con cifrado
  SSE-S3 y URLs prefirmadas (el bucket NO es público).
- Hashers de contraseñas explícitos (Argon2 si está instalado, luego PBKDF2).
- JWT con tiempos de vida cortos, rotación y lista negra de refresh tokens.
- Permisos por defecto IsAuthenticated, throttling interno y CORS restringido.
- Cabeceras de seguridad y logs hacia archivo/consola (CloudWatch Agent).
"""

import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Utilidades para leer variables de entorno
# ---------------------------------------------------------------------------
def _cargar_env(ruta):
    """Carga un archivo .env simple (CLAVE=valor) si existe.

    En producción systemd entrega las variables con EnvironmentFile; esto solo
    facilita el trabajo en local sin agregar dependencias nuevas.
    """
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding='utf-8').splitlines():
        linea = linea.strip()
        if not linea or linea.startswith('#') or '=' not in linea:
            continue
        clave, valor = linea.split('=', 1)
        os.environ.setdefault(clave.strip(), valor.strip().strip('"').strip("'"))


_cargar_env(BASE_DIR / '.env')


def env(nombre, defecto=None):
    return os.environ.get(nombre, defecto)


def env_bool(nombre, defecto=False):
    return str(os.environ.get(nombre, defecto)).lower() in ('1', 'true', 'yes', 'si', 'on')


def env_list(nombre, defecto=''):
    return [v.strip() for v in os.environ.get(nombre, defecto).split(',') if v.strip()]


# ---------------------------------------------------------------------------
# Seguridad básica
# ---------------------------------------------------------------------------
DEBUG = env_bool('DJANGO_DEBUG', False)

SECRET_KEY = env('DJANGO_SECRET_KEY')
if not SECRET_KEY:
    if DEBUG:
        # Solo para desarrollo local. En la EC2 siempre debe venir del .env.
        SECRET_KEY = 'solo-desarrollo-local-no-usar-en-produccion'
    else:
        from django.core.exceptions import ImproperlyConfigured
        raise ImproperlyConfigured('Falta la variable de entorno DJANGO_SECRET_KEY')

ALLOWED_HOSTS = env_list('DJANGO_ALLOWED_HOSTS', '127.0.0.1,localhost')

# Cuando el backend está detrás de Nginx / API Gateway
USE_X_FORWARDED_HOST = env_bool('USE_X_FORWARDED_HOST', False)
if env_bool('BEHIND_HTTPS_PROXY', False):
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')


# ---------------------------------------------------------------------------
# Aplicaciones
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    'core',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # Terceros
    'corsheaders',
    'drf_yasg',
    'rest_framework',
    'rest_framework_simplejwt.token_blacklist',  # logout real de JWT
    'django_filters',
    # Propias
    'api',
]

AUTH_USER_MODEL = 'core.User'

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'core.middleware.SoloDesdeAPIGatewayMiddleware',   # rate limit no se puede saltar
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'


# ---------------------------------------------------------------------------
# Base de datos: Amazon RDS PostgreSQL
# ---------------------------------------------------------------------------
# DB_ENGINE=sqlite solo se usa para correr las pruebas en local sin PostgreSQL.
if env('DB_ENGINE', 'postgresql') == 'sqlite':
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db_pruebas.sqlite3',
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': env('DB_NAME', 'db_dulcearte'),
            'USER': env('DB_USER', 'postgres'),
            'PASSWORD': env('DB_PASSWORD', ''),
            'HOST': env('DB_HOST', 'localhost'),   # endpoint de RDS
            'PORT': env('DB_PORT', '5432'),
            'CONN_MAX_AGE': 60,
            'OPTIONS': {
                # require: el tráfico Django -> RDS viaja cifrado con TLS.
                # verify-full además valida el certificado (requiere DB_SSLROOTCERT
                # apuntando al bundle global-bundle.pem de AWS).
                'sslmode': env('DB_SSLMODE', 'require'),
                **({'sslrootcert': env('DB_SSLROOTCERT')} if env('DB_SSLROOTCERT') else {}),
            },
        }
    }


# ---------------------------------------------------------------------------
# Contraseñas: hashing seguro (Actividad 3)
# ---------------------------------------------------------------------------
# Django nunca guarda la contraseña en texto plano: guarda
#   <algoritmo>$<iteraciones/parámetros>$<salt>$<hash>
# El primer hasher de la lista es el que se usa para contraseñas nuevas; los
# demás permiten verificar contraseñas antiguas y se re-hashean al iniciar sesión.
try:
    import argon2  # noqa: F401  (paquete argon2-cffi)
    _ARGON2 = ['django.contrib.auth.hashers.Argon2PasswordHasher']
except ImportError:
    _ARGON2 = []

PASSWORD_HASHERS = _ARGON2 + [
    'django.contrib.auth.hashers.PBKDF2PasswordHasher',       # PBKDF2 + SHA256
    'django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher',
    'django.contrib.auth.hashers.ScryptPasswordHasher',
]

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
     'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]


# ---------------------------------------------------------------------------
# Internacionalización
# ---------------------------------------------------------------------------
LANGUAGE_CODE = 'es-cl'
TIME_ZONE = 'America/Santiago'
USE_I18N = True
USE_TZ = True


# ---------------------------------------------------------------------------
# Archivos estáticos y media: Amazon S3 (Actividad 6)
# ---------------------------------------------------------------------------
STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'static'
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

USE_S3 = env_bool('USE_S3', False)

if USE_S3:
    # Credenciales: NO se escriben aquí. En la EC2 se usa el rol IAM de la
    # instancia (LabInstanceProfile en AWS Academy) y boto3 las obtiene solo.
    AWS_STORAGE_BUCKET_NAME = env('AWS_STORAGE_BUCKET_NAME')
    AWS_S3_REGION_NAME = env('AWS_S3_REGION_NAME', 'us-east-1')
    AWS_S3_SIGNATURE_VERSION = 's3v4'
    AWS_DEFAULT_ACL = None               # el bucket usa "Bucket owner enforced"
    AWS_QUERYSTRING_AUTH = True          # URLs prefirmadas (bucket privado)
    AWS_QUERYSTRING_EXPIRE = int(env('AWS_QUERYSTRING_EXPIRE', '3600'))
    AWS_S3_FILE_OVERWRITE = False
    AWS_S3_OBJECT_PARAMETERS = {
        'ServerSideEncryption': 'AES256',  # SSE-S3 (cifrado en reposo)
        'CacheControl': 'max-age=86400',
    }

    STORAGES = {
        'default': {   # fotos de comprobante y firmas
            'BACKEND': 'storages.backends.s3.S3Storage',
            'OPTIONS': {'location': 'media'},
        },
        'staticfiles': {   # CSS, JS, imágenes y fuentes
            'BACKEND': 'storages.backends.s3.S3Storage',
            'OPTIONS': {'location': 'static'},
        },
    }
    STATIC_URL = f'https://{AWS_STORAGE_BUCKET_NAME}.s3.amazonaws.com/static/'
    MEDIA_URL = f'https://{AWS_STORAGE_BUCKET_NAME}.s3.amazonaws.com/media/'

# Límite de subida de archivos (fotos de comprobante)
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024


# ---------------------------------------------------------------------------
# Autenticación web (plantillas Django, se mantienen de la Eva 3)
# ---------------------------------------------------------------------------
LOGIN_URL = '/login/'
LOGIN_REDIRECT_URL = '/'
LOGOUT_REDIRECT_URL = '/login/'


# ---------------------------------------------------------------------------
# Django REST Framework + JWT (Actividad 1 y 4)
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
        'rest_framework.authentication.SessionAuthentication',
    ),
    # Todo endpoint exige autenticación salvo que la vista diga lo contrario.
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_FILTER_BACKENDS': (
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ),
    # Throttling interno de Django: segunda capa, complementa al de API Gateway.
    'DEFAULT_THROTTLE_CLASSES': (
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
        'rest_framework.throttling.ScopedRateThrottle',
    ),
    'DEFAULT_THROTTLE_RATES': {
        'anon': env('THROTTLE_ANON', '30/minute'),
        'user': env('THROTTLE_USER', '300/minute'),
        'login': env('THROTTLE_LOGIN', '10/minute'),   # fuerza bruta en /api/token/
    },
    'EXCEPTION_HANDLER': 'api.exceptions.manejador_excepciones',
}

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=int(env('JWT_ACCESS_MINUTES', '30'))),
    'REFRESH_TOKEN_LIFETIME': timedelta(hours=int(env('JWT_REFRESH_HOURS', '12'))),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'UPDATE_LAST_LOGIN': True,
    'ALGORITHM': 'HS256',
    'SIGNING_KEY': env('JWT_SIGNING_KEY', SECRET_KEY),
    'AUTH_HEADER_TYPES': ('Bearer',),
}

SWAGGER_SETTINGS = {
    'SECURITY_DEFINITIONS': {
        'Bearer': {'type': 'apiKey', 'name': 'Authorization', 'in': 'header'},
    },
    'USE_SESSION_AUTH': False,
}


# ---------------------------------------------------------------------------
# CORS / CSRF: solo el frontend autorizado puede llamar a la API desde el navegador
# ---------------------------------------------------------------------------
CORS_ALLOW_ALL_ORIGINS = False
CORS_ALLOWED_ORIGINS = env_list('CORS_ALLOWED_ORIGINS', 'http://localhost:5500,http://127.0.0.1:5500')
CSRF_TRUSTED_ORIGINS = env_list('CSRF_TRUSTED_ORIGINS', '')


# ---------------------------------------------------------------------------
# Cabeceras y cookies de seguridad (varias salen de las alertas de OWASP ZAP)
# ---------------------------------------------------------------------------
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'

# Activar solo cuando el sitio se sirva por HTTPS (si no, el login web falla).
_HTTPS = env_bool('DJANGO_HTTPS', False)
SESSION_COOKIE_SECURE = _HTTPS
CSRF_COOKIE_SECURE = _HTTPS
SECURE_SSL_REDIRECT = _HTTPS and env_bool('DJANGO_SSL_REDIRECT', False)
SECURE_HSTS_SECONDS = 31536000 if _HTTPS else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = _HTTPS


# ---------------------------------------------------------------------------
# Logs (CloudWatch Agent lee el archivo, Actividad 7)
# ---------------------------------------------------------------------------
LOG_DIR = Path(env('DJANGO_LOG_DIR', BASE_DIR / 'logs'))
LOG_DIR.mkdir(parents=True, exist_ok=True)

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'simple': {'format': '{asctime} {levelname} {name} {message}', 'style': '{'},
    },
    'handlers': {
        'console': {'class': 'logging.StreamHandler', 'formatter': 'simple'},
        'archivo': {
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': LOG_DIR / 'dulcearte.log',
            'maxBytes': 5 * 1024 * 1024,
            'backupCount': 3,
            'formatter': 'simple',
            'encoding': 'utf-8',
        },
    },
    'loggers': {
        'django': {'handlers': ['console', 'archivo'], 'level': 'INFO'},
        'dulcearte': {'handlers': ['console', 'archivo'], 'level': 'INFO', 'propagate': False},
    },
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
