"""Permisos por rol para las vistas de DRF.

Uso en una vista:

    permission_classes = [EsTecnico]
    permission_classes = [solo_roles(Rol.CLIENTE, Rol.ADMIN_B2B)]

El rol dice qué tipo de usuario puede entrar. Que además sea dueño del recurso (su
solicitud, su empresa) se resuelve en los selectors, filtrando cada consulta por usuario.
"""

from rest_framework.permissions import BasePermission

from apps.comun.roles import Rol


class _TieneRol(BasePermission):
    roles: frozenset[str] = frozenset()
    message = "Tu tipo de cuenta no puede hacer esto."

    def has_permission(self, request, view) -> bool:
        usuario = request.user
        return bool(usuario and usuario.is_authenticated and usuario.rol in self.roles)


def solo_roles(*roles: Rol) -> type[BasePermission]:
    """Crea una clase de permiso que deja pasar solo a esos roles."""
    nombre = "Solo" + "".join(rol.value.title().replace("_", "") for rol in roles)
    return type(nombre, (_TieneRol,), {"roles": frozenset(rol.value for rol in roles)})


EsCliente = solo_roles(Rol.CLIENTE)
EsTecnico = solo_roles(Rol.TECNICO)
EsAdminB2B = solo_roles(Rol.ADMIN_B2B)
EsOps = solo_roles(Rol.OPS)
