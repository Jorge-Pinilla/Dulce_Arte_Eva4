# Guía paso a paso – Evaluación 4 (Dulce Arte)

Esta guía sigue el orden en que conviene hacer las cosas. Cada paso indica qué criterio de la pauta cubre (P1–P8, O1–O4) y qué evidencia guardar. Al final hay un **índice de evidencias** listo para numerar tus capturas y un **guion para la defensa de 5 minutos**.

> Convención: `IP_BACK` = IP pública de la EC2 backend, `IP_FRONT` = IP pública de la EC2 frontend, `TU_ID_API` = ID de tu API Gateway.

---

## 0. Qué cambió respecto a la Eva 3

| Problema en la Eva 3 | Corrección en la Eva 4 | Criterio |
|---|---|---|
| `SECRET_KEY` y clave de PostgreSQL escritas en `settings.py` (y subidas a GitHub) | Todo se lee desde `.env` (fuera del repo, `chmod 600`) | P4, P5 |
| `CORS_ALLOW_ALL_ORIGINS = True` | Solo se acepta el origen del frontend | P4 |
| Cualquiera podía registrarse como `ADMIN` | Registro limitado a Vendedor, Cocinero o Repartidor | P4 |
| La API solo pedía estar logueado (cualquier rol hacía todo) | Permisos por rol + autorización por objeto | P1, P4 |
| Stock insuficiente lanzaba `ValueError` → error 500 | Respuesta 400 con detalle; descuento atómico con bloqueo de filas | P1 |
| `DespachoViewSet` solo aceptaba multipart (no se podía crear con JSON) | Acepta JSON y multipart | P1 |
| La firma digital del canvas no se guardaba | Se guarda como PNG en S3 (`firma_cliente`) | P1, P7 |
| Las vistas POST web no validaban rol ni datos | Validación de rol, `require_POST` y datos | P4 |
| Kanban sin columnas cuando no había pedidos | Corregido | P2 |
| Frontend y backend en la misma EC2, BD local | EC2 frontend + EC2 backend + RDS + S3 + API Gateway | P3 |
| Sin pruebas | 26 pruebas automáticas | P1, P4 |

**Importante:** la clave `minimon654` y la `SECRET_KEY` antigua quedaron en el historial de Git. No las reutilices en RDS ni en el `.env`. Y quita del README antiguo el usuario y contraseña del superusuario (`jorge123`): en la nueva versión ya no aparecen.

---

## 1. Preparar el repositorio

1. Crea un repositorio nuevo (por ejemplo `Evaluacion4_DulceArte`) o una rama `eva4` en el que ya tienes.
2. Copia el contenido de esta carpeta. **No subas** la carpeta `venv/` ni un archivo `.env` (el `.gitignore` ya los excluye).
3. Prueba en tu PC antes de tocar AWS:
   ```bash
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   set DB_ENGINE=sqlite&& set DJANGO_DEBUG=true&& python manage.py test api
   ```
   Deben pasar las 31 pruebas. **Evidencia E05** (captura de la salida `OK`).

---

## 2. Red y Security Groups (P3, P7)

Crea tres Security Groups en la misma VPC (por defecto):

| Security Group | Entrada permitida | Para qué |
|---|---|---|
| `sg-dulcearte-front` | 80 desde `0.0.0.0/0` · 22 desde **Mi IP** | Página web |
| `sg-dulcearte-back` | 80 desde `0.0.0.0/0` · 22 desde **Mi IP** | API Gateway no tiene IP fija; el acceso directo se bloquea con el header secreto (paso 7) |
| `sg-dulcearte-rds` | 5432 **solo desde `sg-dulcearte-back`** (origen = el security group, no una IP) | La BD no es accesible desde internet |

**Evidencia E10:** reglas de entrada de `sg-dulcearte-rds` mostrando el puerto 5432 con origen `sg-dulcearte-back`.

> AWS Academy: al reiniciar el laboratorio las EC2 cambian de IP pública. Si tu laboratorio permite **Elastic IP**, asigna una a cada EC2. Si no, cada vez que cambie la IP tendrás que actualizar la integración de API Gateway, `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS` y `config.js`.

---

## 3. Amazon RDS PostgreSQL (P3, P7, P8 · Actividad 5)

1. RDS → *Create database* → **Standard create** → PostgreSQL (16 o 17).
2. Plantilla **Free tier** o **Dev/Test**, instancia `db.t3.micro` / `db.t4g.micro`.
3. Identificador: `dulcearte-db`. Usuario maestro: `postgres_admin`. Contraseña nueva y larga (guárdala fuera del repo).
4. Conectividad:
   - *Public access*: **No**.
   - VPC security group: **solo** `sg-dulcearte-rds`.
5. *Additional configuration*:
   - Initial database name: `db_dulcearte`.
   - **Backup**: retención automática de **7 días** (o el máximo que permita el laboratorio) y una ventana de respaldo.
   - **Encryption**: ✅ *Enable encryption* con la clave `aws/rds`. **Se decide al crear**: una instancia creada sin cifrado no se puede cifrar después con un interruptor; habría que sacar un snapshot, copiarlo cifrado y restaurarlo en una instancia nueva.
6. Crear y esperar a que quede *Available*.

**Usuario de aplicación con mínimo privilegio** (recomendado; se hace desde la EC2 backend en el paso 5):
```bash
sudo apt install -y postgresql-client
psql "host=ENDPOINT_RDS user=postgres_admin dbname=postgres sslmode=require"
```
```sql
CREATE USER dulcearte_app WITH PASSWORD 'OtraClaveLarga#2026';
ALTER DATABASE db_dulcearte OWNER TO dulcearte_app;
\q
```

**Evidencias:**
- **E08**: pestaña *Configuration* con `Encryption: Enabled` y la clave KMS.
- **E09**: pestaña *Connectivity & security* con `Publicly accessible: No` y el security group.
- **E11**: verificación TLS desde Django (paso 5.6).

---

## 4. Amazon S3 (P3, P7 · Actividad 6)

1. S3 → *Create bucket* → nombre único, por ejemplo `dulcearte-estaticos-jpinilla`, región `us-east-1`.
2. *Object Ownership*: **ACLs disabled (Bucket owner enforced)**.
3. **Block all public access: activado** (las 4 casillas).
4. *Bucket Versioning*: **Enable** (para poder explicar la diferencia con el cifrado).
5. *Default encryption*: **SSE-S3** (Amazon S3 managed keys). Bucket Key activado.
6. Crear. Luego *Permissions → Bucket policy* → pega `deploy/aws/s3-bucket-policy.json` reemplazando `NOMBRE_DEL_BUCKET`. Esa política **rechaza cualquier acceso que no use HTTPS**.

¿Cómo se sirven los archivos si el bucket es privado? Django genera **URLs prefirmadas** (firmadas con las credenciales del rol IAM de la EC2, válidas por `AWS_QUERYSTRING_EXPIRE` = 1 hora). Así el CSS de Swagger/admin, el banner y las fotos de entrega se ven en el navegador sin hacer público el bucket. Ese es el "mecanismo controlado" que pide la pauta.

Permisos: no se crean access keys. La EC2 backend usa el rol de instancia (**LabInstanceProfile** en AWS Academy) y boto3 toma las credenciales temporales automáticamente.

**Evidencias:**
- **E12**: pestaña *Permissions* con Block Public Access activado y la bucket policy.
- **E13**: pestaña *Properties* con Default encryption SSE-S3 y Versioning habilitado.
- **E14**: objetos `static/` y `media/comprobantes/` dentro del bucket + una imagen de entrega abierta desde la app (URL con `X-Amz-Signature`).
- **E15**: abrir la URL del objeto **sin** firma (`https://bucket.s3.amazonaws.com/static/core/nuevo_banner.png`) → `AccessDenied`.

---

## 5. EC2 backend (P1, P3, P4)

1. EC2 → *Launch instance*: Ubuntu Server 24.04, `t2.micro`/`t3.micro`, key pair, security group `sg-dulcearte-back`.
   *Advanced details → IAM instance profile*: **LabInstanceProfile**.
2. Instalar y clonar:
   ```bash
   sudo apt update && sudo apt install -y python3-pip python3-venv nginx git postgresql-client
   mkdir -p ~/apps && cd ~/apps
   git clone https://github.com/TU_USUARIO/Evaluacion4_DulceArte.git DulceArte
   python3 -m venv venv && source venv/bin/activate
   pip install -r DulceArte/requirements.txt
   ```
3. Certificado de RDS para validar TLS:
   ```bash
   mkdir -p ~/certs && wget -O ~/certs/global-bundle.pem https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem
   ```
4. Variables de entorno:
   ```bash
   cd ~/apps/DulceArte
   cp .env.example .env && nano .env      # completa todos los valores
   chmod 600 .env
   python3 -c "import secrets; print(secrets.token_urlsafe(50))"   # para SECRET_KEY, JWT y API_GATEWAY_SECRET
   ```
   Usa `DB_USER=dulcearte_app` y deja `API_GATEWAY_SECRET` vacío hasta terminar el paso 7 (así puedes probar directo).
5. Base de datos y estáticos:
   ```bash
   set -a && source .env && set +a
   python manage.py migrate
   python manage.py createsuperuser
   python manage.py cargar_datos_prueba
   python manage.py collectstatic --noinput      # sube static/ al bucket S3
   ```
6. **Verificar TLS con RDS (E11)**:
   ```bash
   python manage.py dbshell
   ```
   ```sql
   SELECT ssl, version, cipher FROM pg_stat_ssl WHERE pid = pg_backend_pid();
   SHOW rds.force_ssl;
   ```
   Debe mostrar `ssl = t` y `TLSv1.3` (o 1.2). En PostgreSQL 15 o superior, `rds.force_ssl` viene en `1`: RDS rechaza conexiones sin TLS.
7. Gunicorn y Nginx:
   ```bash
   mkdir -p logs
   sudo cp deploy/backend/gunicorn.service /etc/systemd/system/
   sudo cp deploy/backend/nginx-backend.conf /etc/nginx/sites-available/dulcearte
   sudo ln -sf /etc/nginx/sites-available/dulcearte /etc/nginx/sites-enabled/
   sudo rm -f /etc/nginx/sites-enabled/default
   sudo usermod -aG ubuntu www-data && sudo chmod 750 /home/ubuntu && sudo chmod 770 /home/ubuntu/apps
   sudo systemctl daemon-reload && sudo systemctl enable --now gunicorn
   sudo nginx -t && sudo systemctl restart nginx
   curl http://localhost/api/health/
   ```
8. **Evidencia E16 (persistencia en RDS)**: después de crear un pedido desde el frontend (paso 8), ejecuta en `dbshell`:
   ```sql
   SELECT id, nombre_cliente, estado, fecha_entrega FROM core_pedido ORDER BY id DESC LIMIT 5;
   SELECT nombre, stock_actual FROM core_insumo WHERE nombre = 'Harina de Trigo';
   ```

Para actualizar después de un cambio:
```bash
cd ~/apps/DulceArte && git pull && source ../venv/bin/activate && set -a && source .env && set +a
python manage.py migrate && python manage.py collectstatic --noinput && sudo systemctl restart gunicorn
```

---

## 6. EC2 frontend (P2, P3)

1. Otra EC2 Ubuntu 24.04 con `sg-dulcearte-front` (no necesita rol IAM).
2. Instalar Nginx y copiar el frontend:
   ```bash
   sudo apt update && sudo apt install -y nginx git
   git clone https://github.com/TU_USUARIO/Evaluacion4_DulceArte.git
   sudo mkdir -p /var/www/dulcearte
   sudo cp -r Evaluacion4_DulceArte/frontend/* /var/www/dulcearte/
   ```
3. Edita `/var/www/dulcearte/assets/js/config.js` y pon la URL de API Gateway (paso 7):
   `API_BASE_URL: 'https://TU_ID_API.execute-api.us-east-1.amazonaws.com'`
4. Nginx con cabeceras de seguridad:
   ```bash
   sudo cp Evaluacion4_DulceArte/deploy/frontend/nginx-frontend.conf /etc/nginx/sites-available/dulcearte-front
   sudo sed -i 's/TU_ID_API/el_id_real/' /etc/nginx/sites-available/dulcearte-front
   sudo ln -sf /etc/nginx/sites-available/dulcearte-front /etc/nginx/sites-enabled/
   sudo rm -f /etc/nginx/sites-enabled/default
   sudo nginx -t && sudo systemctl restart nginx
   ```
5. En el `.env` del backend: `CORS_ALLOWED_ORIGINS=http://IP_FRONT` y reinicia Gunicorn.

---

## 7. Amazon API Gateway con rate limit (P6 · Actividad 4)

### 7.1 ¿HTTP API o REST API?

| | HTTP API | REST API |
|---|---|---|
| Costo y latencia | Menor | Mayor |
| Proxy a un backend HTTP | Sí, simple | Sí |
| Throttling por etapa/ruta (rate + burst) | **Sí** | Sí |
| Usage plans y API keys (cuotas por cliente) | No | Sí |
| AWS WAF asociado directo | No | **Sí** |
| CORS administrado | Sí, en la consola | Manual (OPTIONS) |

**Decisión:** HTTP API. Solo se necesita exponer el backend como proxy y limitar solicitudes; es más barata y simple. Si se exigiera WAF (por ejemplo, reglas contra SQLi o bloqueo por IP) o cuotas por cliente con API keys, se usaría REST API.

### 7.2 Crear la API

1. API Gateway → *Create API* → **HTTP API** → *Build*.
2. *Add integration* → **HTTP** · método `ANY` · URL `http://IP_BACK/api/{proxy}`. Nombre: `dulcearte-api`.
3. *Configure routes*: método `ANY`, ruta `/api/{proxy+}`, integración la anterior.
4. *Stages*: `$default` con auto-deploy.
5. Prueba: `https://TU_ID_API.execute-api.us-east-1.amazonaws.com/api/health/` → `{"status":"ok"}`.

> La API acepta rutas con o sin la barra final (`/api/pedidos` y `/api/pedidos/`), así que no importa si el Gateway la conserva o no.

### 7.3 Throttling

*Protect → Throttling* → etapa `$default` → *Edit*: **Rate = 2** solicitudes/segundo, **Burst = 5**.

### 7.4 Que no se pueda saltar el límite entrando directo a la EC2

1. *Integrations* → tu integración → *Parameter mapping* → *Create* → *All incoming requests*:
   - Modificación: **Append** · parámetro `header.X-Origin-Verify` · valor: el mismo `API_GATEWAY_SECRET` del `.env`.
2. En el backend define `API_GATEWAY_SECRET` en `.env` y reinicia Gunicorn.
3. Resultado: `http://IP_BACK/api/health/` → **403** (`Acceso directo no permitido`). Por el Gateway → 200.

### 7.5 CORS

*Develop → CORS*: Allow origin `http://IP_FRONT` · Allow headers `authorization, content-type` · Allow methods `GET, POST, PUT, PATCH, DELETE, OPTIONS` · Max age `300`. Con esto el Gateway responde las solicitudes preflight `OPTIONS`.

### 7.6 Demostrar el rate limit

```bash
python scripts/prueba_rate_limit.py https://TU_ID_API.execute-api.us-east-1.amazonaws.com/api/health/ --total 40 --paralelo 20
python scripts/prueba_rate_limit.py http://IP_BACK/api/health/ --total 5
```
Con el Gateway deben aparecer respuestas **429 Too Many Requests**. Directo a la EC2, todas **403**. Como dice la pauta, los límites de API Gateway son objetivos y no cortan exactamente en la solicitud número 6; lo importante es que aparezcan 429.

Hay una **segunda capa** dentro de Django (throttling de DRF): `/api/token/` acepta 10 intentos por minuto (contra fuerza bruta), usuarios autenticados 300/min y anónimos 30/min.

**Evidencias:**
- **E17**: ruta `ANY /api/{proxy+}` e integración HTTP.
- **E18**: configuración de throttling (rate 2, burst 5).
- **E19**: parameter mapping con `X-Origin-Verify` (tapa el valor del secreto en la captura).
- **E20**: salida del script con 200 y 429 + la prueba directa con 403.

### 7.7 Conceptos que te pueden preguntar (O3)

- **Autenticación**: comprobar quién eres (login → JWT firmado).
- **Autorización**: qué puedes hacer con tu identidad (`PermisoPorRol`, repartidor solo ve sus rutas).
- **Rate limiting / throttling**: cuántas solicitudes por unidad de tiempo acepta el servicio. Protege de abuso y de clientes que saturan, pero no distingue tráfico legítimo de malicioso.
- **Protección DDoS**: absorber ataques volumétricos distribuidos desde miles de IPs. **AWS Shield Standard** viene activado gratis en todas las cuentas y protege la red y el transporte (capas 3 y 4). **Shield Advanced** es pagado y agrega protección en capa 7 y un equipo de respuesta. **AWS WAF** es un firewall de aplicación con reglas (SQLi, XSS, bloqueo por IP o país, rate-based rules) que se asocia a REST API, CloudFront o ALB.
- **Token bucket**: el *burst* es el tamaño del balde; el *rate* es cuántas fichas se recargan por segundo. Cuando el balde se vacía, el Gateway responde 429.

---

## 8. Integración frontend ↔ backend (P2)

1. Abre `http://IP_FRONT` → inicia sesión con `dueno_demo` (contraseña = `DEMO_PASSWORD` del `.env`).
2. Abre las herramientas de desarrollo del navegador (F12) → pestaña **Network**.
3. Crea un pedido en *Nuevo Pedido* y muéstralo en el Kanban.
4. En Network selecciona la solicitud `POST /api/pedidos/` y muestra:
   - URL de `execute-api` (pasa por API Gateway),
   - header `Authorization: Bearer eyJ...`,
   - el cuerpo JSON y la respuesta `201`.
5. Verifica en RDS (paso 5.8) que el pedido existe y que bajó el stock.

Qué hace cada pantalla con la API:

| Pantalla | Llamadas |
|---|---|
| Login / registro | `POST /api/token/`, `POST /api/auth/registro/` |
| Inicio | `GET /api/recursos/` (banner desde S3), `GET /api/pedidos/`, `/api/insumos/`, `/api/despachos/` |
| Nuevo pedido | `GET /api/productos/` (con receta BOM), `POST /api/pedidos/` |
| Catálogo | `GET /api/productos/`, `GET /api/insumos/`, `POST`/`PATCH`/`DELETE /api/productos/` (con receta) |
| Kanban | `GET /api/pedidos/`, `PATCH .../actualizar_kanban/`, `DELETE /api/pedidos/{id}/` |
| Inventario | `GET`, `POST`, `PUT`, `DELETE /api/insumos/`, `POST .../reabastecer/` |
| Despachos | `GET /api/despachos/`, `PATCH .../confirmar_entrega/` (foto multipart o firma JSON), `POST /api/despachos/` |

**Evidencias:** **E01** Swagger (`/api/docs/`) con los endpoints · **E02** login y respuesta con `access`/`refresh` · **E03** solicitud sin token → 401 y con rol incorrecto → 403 · **E04** respuesta 400 con validación (por ejemplo fecha pasada o stock insuficiente) · **E06** Network del navegador con `POST /api/pedidos/` · **E16** consulta en RDS.

### JWT (P4): qué explicar
- `access` dura 30 minutos y `refresh` 12 horas. Al expirar el access, el frontend usa el refresh automáticamente (`api.js`).
- Rotación: cada refresh entrega uno nuevo y el anterior queda en la **blacklist**; el logout también lo invalida.
- El JWT está **firmado** (HS256), no cifrado: cualquiera puede decodificar su contenido (pruébalo en jwt.io), pero no modificarlo sin la clave. Por eso no lleva datos sensibles, solo `user_id`, `username` y `role`.
- El frontend lo guarda en `sessionStorage` (se borra al cerrar la pestaña). El riesgo es XSS, mitigado con escape de todo el texto que viene de la API (`esc()`) y la cabecera Content-Security-Policy.

---

## 9. Contraseñas y criptografía (Actividad 3 · O2)

### Evidencia práctica (E07)
```bash
python manage.py ver_hash_password dueno_demo
```
```sql
-- en dbshell
SELECT username, LEFT(password, 60) FROM core_user;
```
Se ve algo como `pbkdf2_sha256$1500000$RPX8CQhv6x...$eX6QNB2J...` (o `argon2$argon2id$...` si quedó instalado `argon2-cffi`). Muestra también `PASSWORD_HASHERS` en `config/settings.py`.

Formato: `algoritmo$iteraciones$salt$hash`. Para validar un login, Django vuelve a calcular el hash con el mismo salt e iteraciones y compara en tiempo constante. La contraseña nunca se puede "desencriptar". La prueba `test_mismo_password_distinto_hash_por_salt` demuestra que dos usuarios con la misma clave tienen hashes distintos.

### Resumen para la defensa oral
- **Función hash**: convierte cualquier entrada en una salida de largo fijo. Propiedades: determinista, rápida de calcular, irreversible (resistencia a preimagen), resistente a colisiones y con efecto avalancha (un cambio mínimo en la entrada cambia todo el resultado).
- **Hash vs cifrado vs codificación**: el hash es de un solo sentido y no tiene clave. El cifrado es reversible con una clave (AES, el TLS de RDS, SSE-S3). La codificación es reversible sin clave y no da seguridad, solo formato (Base64 de la firma, el contenido visible de un JWT).
- **MD5**: hash de 128 bits roto (se generan colisiones en segundos) y extremadamente rápido. Con GPU se prueban miles de millones de contraseñas por segundo, y para MD5 existen tablas rainbow. No sirve para contraseñas.
- **SHA**: SHA-1 (160 bits) tiene colisiones prácticas demostradas (SHAttered, 2017) y está obsoleto. SHA-2 (SHA-256, SHA-512) es el estándar actual. SHA-3 (Keccak, 2015) usa otra construcción (esponja) y es la alternativa a SHA-2, no su reemplazo obligatorio. Todos son rápidos, así que **solos** tampoco son adecuados para contraseñas.
- **Salt**: valor aleatorio único por usuario (Django lo genera con un generador criptográfico, `secrets`), guardado junto al hash. Hace que contraseñas iguales tengan hashes distintos e inutiliza las tablas rainbow precalculadas.
- **PBKDF2 / Argon2 / bcrypt / scrypt**: funciones **lentas a propósito**. PBKDF2 aplica HMAC-SHA256 1.500.000 veces en Django 6.1. Argon2id (ganador de la Password Hashing Competition 2015) además consume memoria configurable, lo que encarece los ataques con GPU y ASIC. Django usa el primer hasher de `PASSWORD_HASHERS` y re-hashea automáticamente al iniciar sesión si el algoritmo o las iteraciones cambian.

---

## 10. SAST con SonarQube (P5 · Actividad 2 · O1)

1. En tu PC con Docker (SonarQube necesita unos 2 GB de RAM, no lo corras en la t2.micro):
   ```bash
   docker run -d --name sonarqube -p 9000:9000 sonarqube:community
   ```
   Entra a `http://localhost:9000` (admin/admin, cambia la clave) → *Create project manually* → key `dulcearte` → *Locally* → genera un token.
2. **Primero analiza el código de la Eva 3** (el zip original) para tener hallazgos reales:
   ```bash
   # En Git Bash, dentro de la carpeta del zip original de la Eva 3
   cd Proyecto_DulceArte
   SONAR_TOKEN=xxxx bash ../DulceArte/scripts/sonar_scan.sh \
       -Dsonar.projectKey=dulcearte-eva3 -Dsonar.sources=api,core,config \
       -Dsonar.exclusions="**/migrations/**,static/**,venv/**"
   ```
   (Crea antes en SonarQube un segundo proyecto `dulcearte-eva3`, o usa el mismo token si es de tipo global.)
   Hallazgos esperables: `SECRET_KEY` expuesta en `settings.py`, contraseña de BD escrita en el código, política CORS permisiva (`CORS_ALLOW_ALL_ORIGINS`) y code smells (imports sin uso como `authenticate`, comentarios).
3. Analiza la versión Eva 4 (desde la carpeta `DulceArte`: `SONAR_TOKEN=xxxx bash scripts/sonar_scan.sh`) y compara.
4. Documenta al menos un hallazgo con **antes / después**. Ejemplo:

| Hallazgo (Eva 3) | Riesgo | Corrección (Eva 4) |
|---|---|---|
| Secret key de Django en `config/settings.py:23` | Con la clave se pueden falsificar sesiones, tokens de restablecimiento y JWT | `SECRET_KEY = env('DJANGO_SECRET_KEY')`; si falta en producción, Django no arranca |
| Contraseña de PostgreSQL en `settings.py:93` | Cualquiera con acceso al repo entra a la BD | `DB_PASSWORD` desde `.env` con `chmod 600`, usuario de aplicación con mínimo privilegio |
| `CORS_ALLOW_ALL_ORIGINS = True` | Cualquier sitio puede llamar la API desde el navegador de una víctima | Lista blanca `CORS_ALLOWED_ORIGINS` |

Si en la Eva 4 aparece algo que decides no corregir (por ejemplo, un falso positivo), márcalo en SonarQube como *Accepted* o *False positive* con la justificación. Eso también cuenta como "tratamiento justificado".

**Evidencias:** **E21** dashboard de SonarQube Eva 3 vs Eva 4 · **E22** detalle de un hallazgo y su corrección.

---

## 11. DAST con OWASP ZAP (P5 · Actividad 2 · O1)

Solo contra tus propias URLs:
```bash
bash scripts/zap_baseline.sh http://IP_FRONT frontend_eva4
bash scripts/zap_baseline.sh http://IP_BACK/admin/login/ backend_eva4
```
(O con la aplicación ZAP de escritorio: *Automated Scan* → URL → solo *traditional spider*, sin ataque activo.)

- Ideal: corre también ZAP contra la versión **sin** las cabeceras de Nginx (o la Eva 3) para mostrar la diferencia.
- Alertas típicas y cómo quedaron:
  - *Content Security Policy Header Not Set* → resuelta en `nginx-frontend.conf`.
  - *Missing Anti-clickjacking Header* → `X-Frame-Options DENY`.
  - *X-Content-Type-Options Header Missing* → `nosniff`.
  - *Server Leaks Version Information* → `server_tokens off`.
  - *Cookie without Secure flag* → se mantiene porque no hay HTTPS con dominio propio en AWS Academy. Justifícalo: en producción con certificado se activa `DJANGO_HTTPS=true` (cookies Secure + HSTS).
- Analiza a fondo al menos una alerta: qué significa, riesgo, evidencia (URL, header) y corrección.
- Si escaneas a través de API Gateway, el rate limit generará varias 429. Coméntalo, porque demuestra que el control funciona.

### SAST vs DAST (para el informe)

| | SAST (SonarQube) | DAST (OWASP ZAP) |
|---|---|---|
| Analiza | Código fuente sin ejecutarlo (caja blanca) | La aplicación desplegada desde afuera (caja negra) |
| Cuándo | Temprano, en cada commit o pull request | Con la app corriendo (staging o producción autorizada) |
| Detecta | Secretos en código, inyección por concatenación, malas prácticas, bugs, code smells, duplicación | Cabeceras faltantes, cookies inseguras, XSS reflejado, configuración del servidor, exposición de información |
| Ubica la línea exacta | Sí | No, solo la URL afectada |
| Limitaciones | Falsos positivos; no ve configuración del servidor, de AWS ni la red | No ve código no alcanzado; un escaneo pasivo no prueba lógica de negocio; puede afectar el sistema si es activo |

Se complementan: SonarQube encontró las credenciales en el código y ZAP las cabeceras faltantes en Nginx, que no están en el código Python.

**Evidencias:** **E23** reporte HTML de ZAP · **E24** análisis de una alerta antes/después.

---

## 12. Monitoreo con CloudWatch (P8 · Actividad 7 · O4)

1. **SNS**: *Topics → Create topic* (Standard) `dulcearte-alertas` → *Create subscription* → Email → tu correo → **confirma el correo**.
2. **Métricas**: CloudWatch → *Metrics → EC2 → Per-Instance Metrics* → `CPUUtilization`, `NetworkIn`, `NetworkOut`, `StatusCheckFailed` de ambas EC2. Las métricas básicas llegan cada 5 minutos (las detalladas, cada 1 minuto, tienen costo). La memoria y el disco **no** vienen por defecto; requieren el CloudWatch Agent.
3. **Alarma**: *Alarms → Create alarm* → `CPUUtilization` de la EC2 backend → *Average*, período 5 min, `> 70` durante **2 de 2** períodos → acción: notificar a `dulcearte-alertas`. Nombre: `dulcearte-backend-cpu-alta`.
   - Opcional: alarma sobre `StatusCheckFailed >= 1`, o sobre la métrica `4xx` de API Gateway para detectar ráfagas de 429.
4. **Dashboard**: *Dashboards → Create* `DulceArte` con CPU de ambas EC2, `CPUUtilization`/`FreeStorageSpace`/`DatabaseConnections` de RDS y `Count`/`4xx` de API Gateway.
5. (Ampliación) **Logs** con el agente, si el laboratorio lo permite:
   ```bash
   wget https://amazoncloudwatch-agent.s3.amazonaws.com/ubuntu/amd64/latest/amazon-cloudwatch-agent.deb
   sudo dpkg -i amazon-cloudwatch-agent.deb
   sudo cp deploy/aws/cloudwatch-agent.json /opt/aws/amazon-cloudwatch-agent/etc/config.json
   sudo /opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a fetch-config -m ec2 -s -c file:/opt/aws/amazon-cloudwatch-agent/etc/config.json
   ```
   Así los logs de Django (`logs/dulcearte.log`, incluidos los accesos bloqueados y los throttling) llegan al grupo `dulcearte-backend-django`.

Diferencia: **métrica** = valor numérico en el tiempo (CPU 35 %). **Log** = registro de texto de un evento ("Pedido #12 creado por vendedor_demo"). **Alarma** = regla que vigila una métrica contra un umbral y cambia de estado (OK → ALARM) disparando una acción (SNS).

**Evidencias:** **E25** gráfico de CPUUtilization · **E26** configuración de la alarma con la acción SNS · **E27** suscripción SNS confirmada.

---

## 13. Respaldos y recuperación (P8 · Actividad 8 · O4)

1. **Respaldo automático**: RDS → tu instancia → *Maintenance & backups*: retención (7 días), ventana de backup y *Latest restore time*. **E28**.
2. **Snapshot manual**: *Actions → Take snapshot* → `dulcearte-manual-eva4`. **E29** (snapshot en estado *Available*; como la instancia está cifrada, el snapshot también).
3. Diferencias:

| | Backup automático | Snapshot manual |
|---|---|---|
| Quién lo crea | RDS, una vez al día en la ventana + logs de transacciones | Tú, cuando quieras (o una Lambda) |
| Duración | Se borra al vencer la retención (1 a 35 días) o al eliminar la instancia | Permanece hasta que lo borres |
| Recuperación | **Point-in-time** a cualquier segundo dentro de la retención (hasta unos 5 minutos antes del presente) | Al momento exacto del snapshot |

4. Alternativas de recuperación: *Restore to point in time*, *Restore snapshot*, copiar el snapshot a otra región o cuenta, `pg_dump`/`pg_restore` lógico. **Toda restauración crea una instancia nueva**: después se cambia `DB_HOST` en el `.env` y se reinicia Gunicorn.
5. **Cada 7 horas** (ampliación; el backup nativo de RDS es diario y no se puede configurar cada 7 horas):
   - Lambda → *Create function* → Python 3.12 → rol existente **LabRole** → pega `deploy/aws/lambda_respaldo_rds.py`.
   - Variables: `DB_INSTANCE_ID=dulcearte-db`, `SNS_TOPIC_ARN=<ARN de dulcearte-alertas>`, `SNAPSHOTS_A_MANTENER=8`. Timeout de 1 minuto.
   - *Test* → debe aparecer un snapshot `dulcearte-cada7h-...` y llegarte un correo.
   - EventBridge → *Scheduler → Create schedule* → recurrente → *rate-based* `rate(7 hours)` → destino: AWS Lambda → tu función → rol LabRole.
   - **E30** Lambda + schedule + correo de SNS.

---

## 14. Uso de IA (entregable obligatorio)

La pauta exige al menos dos recomendaciones de IA contrastadas con documentación oficial. Esta tabla sale de las recomendaciones aplicadas en este proyecto. Revisa tú mismo cada enlace y agrega la captura de la conversación con la IA.

| # | Recomendación de la IA | Documentación oficial con que se contrastó | Decisión |
|---|---|---|---|
| 1 | Sacar `SECRET_KEY` y credenciales del código y usar variables de entorno | Django *Deployment checklist* (sección SECRET_KEY) | **Aplicada** (`settings.py`, `.env`) |
| 2 | Usar Argon2 o PBKDF2 para las contraseñas, nunca MD5 o SHA sin más | Django *Password management in Django* | **Aplicada**: Argon2 si está instalado; si no, PBKDF2-SHA256 |
| 3 | Restringir CORS a orígenes conocidos | Documentación de django-cors-headers | **Aplicada** |
| 4 | Bucket privado con Block Public Access + URLs prefirmadas en vez de bucket público | AWS S3 *Blocking public access* y *Sharing objects with presigned URLs* | **Aplicada** |
| 5 | Forzar TLS hacia RDS y validar el certificado | AWS RDS *Using SSL with a PostgreSQL DB instance* | **Aplicada** (`sslmode=verify-full` + `global-bundle.pem`) |
| 6 | Guardar el JWT en cookie `HttpOnly` en vez de `sessionStorage` | OWASP *JWT Cheat Sheet* / *HTML5 Security Cheat Sheet* | **Descartada por ahora**: frontend y API están en dominios distintos (EC2 y execute-api) sin HTTPS propio; las cookies cross-site exigen `SameSite=None; Secure`. Se mitigó XSS con CSP y escape de datos. |
| 7 | Activar `SECURE_SSL_REDIRECT` y HSTS | Django *Deployment checklist* (HTTPS) | **Descartada en el laboratorio** (sin certificado ni dominio); queda lista con `DJANGO_HTTPS=true` |

---

## 15. Índice de evidencias (numera tus capturas así)

| N° | Evidencia | Criterio |
|---|---|---|
| E01 | Swagger con todos los endpoints | P1 |
| E02 | Login JWT: respuesta con access/refresh/usuario | P4 |
| E03 | 401 sin token y 403 con rol sin permiso | P4 |
| E04 | 400 por validación (fecha pasada / stock insuficiente) | P1 |
| E05 | `python manage.py test api` → 31 tests OK | P1, P4 |
| E06 | Frontend creando pedido + pestaña Network (`execute-api`, Bearer, JSON, 201) | P2 |
| E07 | Hash de contraseña (`ver_hash_password` + SELECT) y `PASSWORD_HASHERS` | P4, O2 |
| E08 | RDS: cifrado en reposo habilitado | P7 |
| E09 | RDS: no pública, security group | P3, P7 |
| E10 | Security group RDS: 5432 solo desde sg-backend | P7 |
| E11 | `pg_stat_ssl` con ssl = t y `rds.force_ssl` | P7 |
| E12 | S3: Block Public Access + bucket policy | P7 |
| E13 | S3: SSE-S3 + versionado | P7 |
| E14 | S3: objetos static/ y media/ + imagen con URL prefirmada | P3, P7 |
| E15 | S3: URL sin firma → AccessDenied | P7 |
| E16 | Pedido creado desde el frontend visible en RDS | P2 |
| E17 | API Gateway: ruta e integración | P6 |
| E18 | API Gateway: throttling 2/5 | P6 |
| E19 | API Gateway: parameter mapping X-Origin-Verify | P6 |
| E20 | Script de rate limit con 429 + acceso directo 403 | P6 |
| E21 | SonarQube Eva 3 vs Eva 4 | P5 |
| E22 | Hallazgo SonarQube corregido (antes/después) | P5 |
| E23 | Reporte OWASP ZAP | P5 |
| E24 | Alerta ZAP analizada (antes/después) | P5 |
| E25 | CloudWatch: métricas CPU | P8 |
| E26 | CloudWatch: alarma con acción SNS | P8 |
| E27 | SNS: suscripción confirmada | P8 |
| E28 | RDS: backup automático (retención y ventana) | P8 |
| E29 | RDS: snapshot manual | P8 |
| E30 | (Ampliación) Lambda + EventBridge cada 7 h + correo SNS | P8 |

Cada captura debe mostrar la **configuración o el resultado**, no solo el nombre del servicio.

---

## 16. Guion para la defensa (5 minutos)

**1:00 – Demostración funcional**
1. `http://IP_FRONT` → login como `vendedor_demo` → *Nuevo Pedido* con F12 abierto (Network).
2. Muestra el `POST` a `execute-api...amazonaws.com/api/pedidos/` → `201`.
3. En la terminal de la EC2 backend (ya abierta): `SELECT ... FROM core_pedido ORDER BY id DESC LIMIT 1;` → está el pedido y el stock bajó.

**1:30 – Arquitectura y seguridad AWS**
Abre el índice de evidencias. Recorre: API Gateway (throttling + header), RDS (cifrado, no pública, SG 5432), S3 (privado, SSE-S3, URL prefirmada). Ejecuta en vivo `prueba_rate_limit.py` → 429.

**0:30 – SAST, DAST y monitoreo**
SonarQube antes/después, reporte ZAP, alarma de CloudWatch, snapshot.

**2:00 – Preguntas**
Repasa las secciones 7.7, 8 (JWT), 9, 11 (tabla SAST/DAST), 12 y 13.

### Si el profesor pide una modificación rápida
- **Nuevo filtro**: agrega el campo a `filterset_fields` del ViewSet (por ejemplo `filterset_fields = ['estado', 'producto', 'nombre_cliente']` en `PedidoViewSet`) y prueba `GET /api/pedidos/?nombre_cliente=Ana`.
- **Nueva validación**: agrega un método `validate_<campo>` en el serializer (ejemplo: `validate_precio_base` en `ProductoSerializer` exigiendo un mínimo de 1000).
- **Cambiar permisos**: modifica `roles_lectura`, `roles_escritura` o `roles_borrado` en la vista.
- **Consulta SQL**: `SELECT p.nombre, COUNT(*) FROM core_pedido pe JOIN core_producto p ON p.id = pe.producto_id GROUP BY p.nombre;`

---

## 17. Checklist final

- [ ] `.env` en la EC2 con `chmod 600` y sin subir a GitHub
- [ ] Contraseñas nuevas (no reutilizar `minimon654` ni la SECRET_KEY de la Eva 3)
- [ ] RDS cifrada, no pública, SG 5432 solo desde el backend, backups automáticos activos
- [ ] Bucket S3 privado, SSE-S3, versionado, política TLS, `collectstatic` ejecutado
- [ ] API Gateway HTTP API con throttling 2/5, header secreto y CORS
- [ ] `config.js` del frontend apuntando a API Gateway
- [ ] Alarma CloudWatch + SNS confirmado
- [ ] Snapshot manual creado
- [ ] Reportes SonarQube y ZAP guardados
- [ ] Tabla de uso de IA con enlaces revisados
- [ ] Evidencias E01–E30 numeradas y accesibles antes de la clase
