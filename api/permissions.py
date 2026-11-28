"""
Autorización por roles (Actividad 1: "autorización sobre recursos").

La autenticación (JWT) responde "¿quién eres?". Estas clases responden
"¿qué puedes hacer?", usando el mismo esquema de roles de las vistas web.
"""
from rest_framework.permissions import BasePermission, SAFE_METHODS

TODOS = ('ADMIN', 'DUENO', 'VENDEDOR', 'COCINERO', 'REPARTIDOR')
GESTION = ('ADMIN', 'DUENO')


def rol_de(user):
    if not user or not user.is_authenticated:
        return None
    # Un superusuario creado con createsuperuser siempre tiene acceso total.
    if user.is_superuser:
        return 'ADMIN'
    return getattr(user, 'role', None)


class PermisoPorRol(BasePermission):
    """
    Permiso configurable desde la vista:

        roles_lectura   -> roles que pueden usar GET/HEAD/OPTIONS
        roles_escritura -> roles que pueden usar POST/PUT/PATCH
        roles_borrado   -> roles que pueden usar DELETE
        roles_por_accion = {'nombre_accion': (...)}  -> sobrescribe por @action
    """
    message = 'Tu rol no tiene permiso para realizar esta operación.'

    def has_permission(self, request, view):
        rol = rol_de(request.user)
        if rol is None:
            return False

        accion = getattr(view, 'action', None)
        por_accion = getattr(view, 'roles_por_accion', {})
        if accion in por_accion:
            return rol in por_accion[accion]

        if request.method in SAFE_METHODS:
            permitidos = getattr(view, 'roles_lectura', TODOS)
        elif request.method == 'DELETE':
            permitidos = getattr(view, 'roles_borrado', GESTION)
        else:
            permitidos = getattr(view, 'roles_escritura', GESTION)
        return rol in permitidos
