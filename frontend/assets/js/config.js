/*
 * Configuración del frontend.
 *
 * API_BASE_URL debe ser la URL de invocación de Amazon API Gateway (NO la IP de la
 * EC2 del backend). Así todas las solicitudes pasan por el rate limit del Gateway.
 *   Ejemplo: https://abc123xyz.execute-api.us-east-1.amazonaws.com
 *
 * Para probar en local con `python manage.py runserver`: http://127.0.0.1:8000
 */
window.DULCEARTE_CONFIG = {
    API_BASE_URL: 'https://CAMBIAR.execute-api.us-east-1.amazonaws.com',
};
