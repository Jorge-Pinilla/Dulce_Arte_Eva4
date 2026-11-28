"""Respuestas de error JSON uniformes y sin filtrar detalles internos."""
import logging

from django.db import IntegrityError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger('dulcearte')


def manejador_excepciones(exc, context):
    respuesta = exception_handler(exc, context)

    if respuesta is not None:
        if respuesta.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
            logger.warning('Throttling aplicado a %s', context['request'].path)
        return respuesta

    if isinstance(exc, IntegrityError):
        return Response(
            {'error': 'La operación viola una restricción de integridad de los datos.'},
            status=status.HTTP_409_CONFLICT,
        )

    # Error no controlado: se registra en el log (CloudWatch) pero al cliente
    # no se le muestra el traceback (evita fuga de información).
    logger.exception('Error no controlado en %s', context['request'].path)
    return Response(
        {'error': 'Error interno del servidor.'},
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
