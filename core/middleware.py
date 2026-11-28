"""
Obliga a que las llamadas a la API lleguen a través de Amazon API Gateway.

Problema: si alguien llama directo a http://<IP-EC2-backend>/api/... se salta el
rate limit del Gateway. Solución: el Gateway agrega un header secreto a cada
solicitud (parameter mapping) y Django rechaza con 403 lo que no lo trae.

- Se activa solo si existe la variable de entorno API_GATEWAY_SECRET.
- Se permite sin header: /api/docs/ (Swagger) y las solicitudes de la interfaz
  web antigua (plantillas Django) que ya vienen autenticadas por sesión + CSRF.
"""
import hmac
import logging
import os

from django.http import JsonResponse

logger = logging.getLogger('dulcearte')

HEADER = 'HTTP_X_ORIGIN_VERIFY'          # "X-Origin-Verify" en API Gateway
RUTAS_LIBRES = ('/api/docs/',)


class SoloDesdeAPIGatewayMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.secreto = os.environ.get('API_GATEWAY_SECRET', '')

    def __call__(self, request):
        if self.secreto and request.path.startswith('/api/') and not request.path.startswith(RUTAS_LIBRES):
            recibido = request.META.get(HEADER, '')
            via_gateway = hmac.compare_digest(recibido, self.secreto)
            sesion_web = request.user.is_authenticated and 'HTTP_AUTHORIZATION' not in request.META
            if not via_gateway and not sesion_web:
                logger.warning('Acceso directo a la API bloqueado: %s desde %s',
                               request.path, request.META.get('REMOTE_ADDR'))
                return JsonResponse(
                    {'error': 'Acceso directo no permitido. Usa la URL de API Gateway.'}, status=403)
        return self.get_response(request)
