# Dulce Arte – Sistema de gestión para pastelería (Evaluación 4)

API REST en Django REST Framework + frontend web separado para gestionar una pastelería artesanal: pedidos personalizados, tablero Kanban de producción, inventario de insumos con recetas (BOM) y despachos con firma digital o comprobante fotográfico.

Continuación de la Evaluación 3. Esta versión separa la aplicación en una arquitectura distribuida sobre AWS y agrega seguridad, monitoreo y respaldos. La guía completa de despliegue y evidencias está en **[GUIA_EVA4.md](GUIA_EVA4.md)**.

## Arquitectura

```
Navegador ──► EC2 Frontend (Nginx: HTML/CSS/JS)
    │
    └──(fetch JSON + JWT)──► Amazon API Gateway (HTTP API, throttling 2 req/s, ráfaga 5)
                                   │  agrega header secreto X-Origin-Verify
                                   ▼
                     EC2 Backend (Nginx → Gunicorn → Django REST Framework)
                         │                         │
                         ▼ TLS (5432)              ▼ rol IAM, SSE-S3, URL prefirmadas
              Amazon RDS PostgreSQL           Amazon S3 (static/ y media/)
              (cifrado en reposo, backups)

CloudWatch (métricas EC2 + alarma → SNS)   ·   Lambda + EventBridge Scheduler (snapshot cada 7 h → SNS)
SonarQube (SAST) y OWASP ZAP (DAST) se ejecutan fuera del flujo de solicitudes.
```

| Componente | Qué hace en este proyecto |
|---|---|
| EC2 frontend | Sirve `frontend/` con Nginx y cabeceras de seguridad (CSP, X-Frame-Options, etc.) |
| EC2 backend | Ejecuta Django REST Framework con Gunicorn detrás de Nginx |
| RDS PostgreSQL | Base de datos, conexión TLS (`sslmode=verify-full`), cifrado en reposo |
| S3 | Archivos estáticos (CSS, JS, imágenes, fuentes) y fotos/firmas de entrega, bucket privado |
| API Gateway | Única puerta de entrada a la API, con rate limit |
| CloudWatch + SNS | Métricas, alarma de CPU y notificación por correo |
| JWT | Autenticación de todos los endpoints protegidos |

## Tecnologías

- Python 3.12+, Django 6.1, Django REST Framework 3.18, SimpleJWT (con blacklist), drf-yasg (Swagger), django-filter, django-cors-headers
- PostgreSQL (`psycopg2-binary`), django-storages + boto3 (S3), argon2-cffi
- Frontend: HTML + Bootstrap 5 + JavaScript (fetch), mismo diseño que las plantillas de la Eva 3
- Gunicorn + Nginx en Ubuntu 24.04

## Modelos (6 entidades relacionadas)

| Modelo | Relación |
|---|---|
| `User` | Usuario con rol (`ADMIN`, `DUENO`, `VENDEDOR`, `COCINERO`, `REPARTIDOR`) |
| `Insumo` | Materia prima con stock actual y crítico (nombre único, no negativos) |
| `Producto` | Producto del catálogo, `ingredientes` → RecetaBOM |
| `RecetaBOM` | FK a Producto y a Insumo (par único) con la cantidad que consume |
| `Pedido` | FK a User (quien lo registra) y a Producto, estado Kanban |
| `Despacho` | 1:1 con Pedido, FK a User repartidor, foto y firma (en S3) |

## Reglas de negocio

- **Descuento BOM atómico:** al crear un pedido se bloquean los insumos (`select_for_update`) y se descuenta la receta. Si falta stock de cualquiera, responde `400` con el detalle y no descuenta nada.
- **Catálogo:** Cocinero, Dueño y Admin agregan tortas con su receta desde la pantalla *Catálogo*. Una torta con pedidos no se puede eliminar.
- **Eliminar pedido en "Recibido"** devuelve los insumos al inventario.
- **Kanban:** `RECIBIDO → PREPARACION → HORNEADO → CALIDAD → LISTO`. `DESPACHADO` solo se asigna al confirmar la entrega.
- **Entrega:** requiere pedido en `LISTO` y foto o firma (o ambas). Un repartidor solo ve y confirma sus rutas o las no asignadas.

## Roles y permisos de la API

| Recurso | Leer | Crear / editar | Eliminar |
|---|---|---|---|
| `/api/pedidos/` | Vendedor, Cocinero, Dueño, Admin | Vendedor, Dueño, Admin | Cocinero, Dueño, Admin |
| `PATCH /api/pedidos/{id}/actualizar_kanban/` | | Cocinero, Dueño, Admin | |
| `/api/insumos/` (+ `POST /reabastecer/`) | Cocinero, Dueño, Admin | Cocinero, Dueño, Admin | Cocinero, Dueño, Admin |
| `/api/productos/` (con receta) | Todos | Cocinero, Dueño, Admin | Dueño, Admin |
| `/api/recetas/` | Vendedor, Cocinero, Dueño, Admin | Cocinero, Dueño, Admin | Cocinero, Dueño, Admin |
| `/api/despachos/` | Repartidor*, Dueño, Admin | Dueño, Admin | Dueño, Admin |
| `PATCH /api/despachos/{id}/confirmar_entrega/` | | Repartidor*, Dueño, Admin | |
| `/api/usuarios/?role=REPARTIDOR` | Dueño, Admin | | |

\* Solo sus rutas o las no asignadas. Un superusuario se trata como `ADMIN`. El registro público solo permite Vendedor, Cocinero o Repartidor.

## Endpoints

| Método y ruta | Descripción | Auth |
|---|---|---|
| `POST /api/token/` | Login: devuelve `access`, `refresh` y `usuario` (limitado a 10/min) | No |
| `POST /api/token/refresh/` | Renueva el access (rota el refresh) | No |
| `POST /api/auth/registro/` | Registro con validación de contraseña | No |
| `GET /api/auth/me/` | Datos del usuario del token | JWT |
| `POST /api/auth/logout/` | Invalida el refresh token (blacklist) | JWT |
| `GET /api/health/` | Estado del backend | No |
| `GET /api/recursos/` | URL prefirmada del banner en S3 | JWT |
| CRUD `/api/pedidos/`, `/api/insumos/`, `/api/productos/`, `/api/recetas/`, `/api/despachos/` | GET, POST, PUT, PATCH, DELETE | JWT |
| `GET /api/docs/` | Swagger | No |

Crear una torta con su receta en una sola solicitud (Cocinero, Dueño o Admin):

```json
POST /api/productos/
{
  "nombre": "Torta Pistacho Frambuesa",
  "descripcion": "Bizcocho de pistacho con crema de frambuesa",
  "precio_base": 24990,
  "receta": [
    {"insumo": 1, "cantidad_necesaria": "0.45"},
    {"insumo": 7, "cantidad_necesaria": "0.30"}
  ]
}
```
Validaciones: nombre único (sin importar mayúsculas), precio de al menos $1.000, al menos un ingrediente, sin insumos repetidos y cantidades mayores a 0. Con `PATCH` y `receta` se reemplaza la receta completa; los pedidos ya registrados no cambian.

Filtros: `?estado=LISTO`, `?search=fresa`, `?ordering=-fecha_entrega`, `?confirmacion_firma=false&pedido__estado=LISTO`.

Códigos usados: `200`, `201`, `204`, `205`, `400` (validación o stock), `401` (sin token o token inválido), `403` (rol sin permiso o acceso directo sin pasar por API Gateway), `404`, `409` (conflicto de integridad), `429` (rate limit).

```bash
API=https://TU_ID.execute-api.us-east-1.amazonaws.com
TOKEN=$(curl -s -X POST $API/api/token/ -H "Content-Type: application/json" \
  -d '{"username":"vendedor_demo","password":"<DEMO_PASSWORD>"}' | python -c "import sys,json;print(json.load(sys.stdin)['access'])")

curl -X POST $API/api/pedidos/ -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"producto":1,"nombre_cliente":"María González","detalles_diseno":"Dedicatoria en fondant",
       "fecha_entrega":"2027-01-15T15:00:00-03:00","direccion_entrega":"Av. Alemania 0123, Temuco"}'
```

## Ejecutar en local

```bash
python -m venv venv
venv\Scripts\activate            # Windows  (Linux/Mac: source venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env           # editar: DJANGO_DEBUG=true, USE_S3=false, DB_* locales
python manage.py migrate
python manage.py cargar_datos_prueba
python manage.py createsuperuser
python manage.py runserver
```

Frontend local: en `frontend/assets/js/config.js` pon `API_BASE_URL: 'http://127.0.0.1:8000'`, agrega `http://127.0.0.1:5500` a `CORS_ALLOWED_ORIGINS` y sirve la carpeta con `python -m http.server 5500 --directory frontend`.

## Pruebas automáticas

```bash
# Sin PostgreSQL (usa SQLite solo para las pruebas)
set DB_ENGINE=sqlite&& set DJANGO_DEBUG=true&& python manage.py test api      # Windows (cmd)
DB_ENGINE=sqlite DJANGO_DEBUG=true python manage.py test api                  # Linux/Mac
```

Las 31 pruebas cubren: hash de contraseñas y salt, registro sin escalamiento de privilegios, JWT (401, login, logout con blacklist), permisos por rol (403), CRUD completo con validaciones, descuento BOM atómico, flujo Kanban → entrega con firma, acceso por objeto del repartidor, catálogo de tortas con receta (crear, editar, validaciones y descuento al venderla), bloqueo de acceso directo sin API Gateway y rutas con o sin barra final.

## Comandos útiles

| Comando | Para qué |
|---|---|
| `python manage.py cargar_datos_prueba` | Usuarios demo por rol (`vendedor_demo`, `cocinero_demo`, `repartidor_demo`, `dueno_demo`) y datos de ejemplo |
| `python manage.py ver_hash_password <usuario>` | Evidencia de que la contraseña se guarda con hash y salt |
| `python manage.py collectstatic --noinput` | Con `USE_S3=true` sube los estáticos al bucket |
| `python scripts/prueba_rate_limit.py <url>` | Demuestra el throttling (HTTP 429) |
| `bash scripts/zap_baseline.sh <url>` | DAST con OWASP ZAP Baseline |
| `SONAR_TOKEN=... bash scripts/sonar_scan.sh` | SAST con SonarQube |

## Estructura

```
config/        settings (variables de entorno), urls
core/          modelos, servicios (reglas de negocio), vistas web Eva 3, middleware, comandos
api/           serializers, permisos por rol, viewsets, urls, tests
templates/     plantillas web de la Eva 3 (se mantienen)
frontend/      interfaz para la EC2 frontend (HTML + JS que consume la API)
deploy/        Nginx, systemd, política S3, Lambda de respaldo, agente CloudWatch
scripts/       prueba de rate limit, ZAP, SonarQube
```

## Autor

Jorge Ignacio Pinilla Muñoz · Sección AP-N4-C2 · 2026
