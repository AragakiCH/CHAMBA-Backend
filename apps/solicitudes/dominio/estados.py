"""Máquina de estados de la solicitud.

Una solicitud nace `publicada` y termina en `confirmado`, `cancelada` o `expirada`.
Ninguna capa cambia el estado a mano: el servicio pregunta aquí con `siguiente()` y
esta tabla decide si la acción existe en ese estado y si ese rol puede pedirla.

    publicada -> con_ofertas -> asignada -> en_camino -> llego -> en_trabajo
              -> terminado -> confirmado

Actualizar la solicitud no es una transición: el estado se queda igual, sube la versión
y las ofertas previas pasan a `desactualizada`. El dinero solo se mueve en `confirmado`.
"""

from dataclasses import dataclass
from enum import StrEnum

from apps.comun.roles import Rol

from .errores import RolNoAutorizado, TransicionInvalida

# El reloj del sistema (tareas de Celery). No es un usuario, por eso no está en Rol.
SISTEMA = "sistema"


class Estado(StrEnum):
    PUBLICADA = "publicada"
    CON_OFERTAS = "con_ofertas"
    ASIGNADA = "asignada"
    EN_CAMINO = "en_camino"
    LLEGO = "llego"
    EN_TRABAJO = "en_trabajo"
    TERMINADO = "terminado"
    CONFIRMADO = "confirmado"
    EN_DISPUTA = "en_disputa"
    CANCELADA = "cancelada"
    EXPIRADA = "expirada"


class Accion(StrEnum):
    OFERTAR = "ofertar"
    ELEGIR = "elegir"
    ACEPTAR_PRECIO_FIJO = "aceptar_precio_fijo"
    SALIR = "salir"
    LLEGAR = "llegar"
    INICIAR = "iniciar"
    AMPLIAR = "ampliar"
    TERMINAR = "terminar"
    CONFIRMAR = "confirmar"
    DISPUTAR = "disputar"
    RESOLVER_CON_COBRO = "resolver_con_cobro"
    RESOLVER_SIN_COBRO = "resolver_sin_cobro"
    CANCELAR = "cancelar"
    EXPIRAR = "expirar"


class ResultadoDisputa(StrEnum):
    TOTAL = "total"
    PARCIAL = "parcial"
    NULO = "nulo"  # no se cobra: activa la Garantía CHAMBA


@dataclass(frozen=True, slots=True)
class Transicion:
    roles: frozenset[str]
    destino: Estado


def _t(destino: Estado, *roles: str) -> Transicion:
    return Transicion(frozenset(str(rol) for rol in roles), destino)


# En B2B la administradora es quien pide el servicio: puede lo mismo que el cliente.
_QUIEN_PIDE = (Rol.CLIENTE, Rol.ADMIN_B2B)

# (estado actual, acción) -> quién puede pedirla y a qué estado lleva.
# Cada fila tiene además una guarda que valida el servicio; están en reglas.py.
TRANSICIONES: dict[tuple[Estado, Accion], Transicion] = {
    # --- subasta
    (Estado.PUBLICADA, Accion.OFERTAR): _t(Estado.CON_OFERTAS, Rol.TECNICO),
    # Las ofertas siguientes no cambian el estado, pero siguen permitidas.
    (Estado.CON_OFERTAS, Accion.OFERTAR): _t(Estado.CON_OFERTAS, Rol.TECNICO),
    (Estado.CON_OFERTAS, Accion.ELEGIR): _t(Estado.ASIGNADA, *_QUIEN_PIDE),
    # Solicitudes a precio fijo: gana el primer técnico que acepta.
    (Estado.PUBLICADA, Accion.ACEPTAR_PRECIO_FIJO): _t(Estado.ASIGNADA, Rol.TECNICO),
    (Estado.PUBLICADA, Accion.EXPIRAR): _t(Estado.EXPIRADA, SISTEMA),
    # --- trabajo
    (Estado.ASIGNADA, Accion.SALIR): _t(Estado.EN_CAMINO, Rol.TECNICO),
    (Estado.EN_CAMINO, Accion.LLEGAR): _t(Estado.LLEGO, Rol.TECNICO),
    (Estado.LLEGO, Accion.INICIAR): _t(Estado.EN_TRABAJO, Rol.TECNICO),
    (Estado.EN_TRABAJO, Accion.AMPLIAR): _t(Estado.EN_TRABAJO, Rol.TECNICO),
    (Estado.EN_TRABAJO, Accion.TERMINAR): _t(Estado.TERMINADO, Rol.TECNICO),
    # --- cierre
    # El reloj confirma a las 24 h sin reclamo (conformidad tácita).
    (Estado.TERMINADO, Accion.CONFIRMAR): _t(Estado.CONFIRMADO, *_QUIEN_PIDE, SISTEMA),
    (Estado.TERMINADO, Accion.DISPUTAR): _t(Estado.EN_DISPUTA, *_QUIEN_PIDE),
    (Estado.EN_DISPUTA, Accion.RESOLVER_CON_COBRO): _t(Estado.CONFIRMADO, Rol.OPS),
    (Estado.EN_DISPUTA, Accion.RESOLVER_SIN_COBRO): _t(Estado.CANCELADA, Rol.OPS),
    # --- cancelación: cualquier estado anterior a `terminado`
    # Antes del match no hay técnico asignado, así que el técnico solo cancela después.
    (Estado.PUBLICADA, Accion.CANCELAR): _t(Estado.CANCELADA, *_QUIEN_PIDE, Rol.OPS),
    (Estado.CON_OFERTAS, Accion.CANCELAR): _t(Estado.CANCELADA, *_QUIEN_PIDE, Rol.OPS),
    (Estado.ASIGNADA, Accion.CANCELAR): _t(Estado.CANCELADA, *_QUIEN_PIDE, Rol.TECNICO, Rol.OPS),
    (Estado.EN_CAMINO, Accion.CANCELAR): _t(Estado.CANCELADA, *_QUIEN_PIDE, Rol.TECNICO, Rol.OPS),
    (Estado.LLEGO, Accion.CANCELAR): _t(Estado.CANCELADA, *_QUIEN_PIDE, Rol.TECNICO, Rol.OPS),
    (Estado.EN_TRABAJO, Accion.CANCELAR): _t(Estado.CANCELADA, *_QUIEN_PIDE, Rol.TECNICO, Rol.OPS),
}

ESTADOS_FINALES = frozenset({Estado.CONFIRMADO, Estado.CANCELADA, Estado.EXPIRADA})
# Visibles en el radar de los técnicos.
ESTADOS_ABIERTOS = frozenset({Estado.PUBLICADA, Estado.CON_OFERTAS})
# Con técnico asignado y sin cerrar.
ESTADOS_EN_CURSO = frozenset(
    {Estado.ASIGNADA, Estado.EN_CAMINO, Estado.LLEGO, Estado.EN_TRABAJO, Estado.TERMINADO}
)
# Desde `asignada` hay match: se revelan dirección y teléfonos, y cancelar tiene costo.
ESTADOS_TRAS_MATCH = frozenset({Estado.ASIGNADA, Estado.EN_CAMINO, Estado.LLEGO, Estado.EN_TRABAJO})


def siguiente(estado: Estado, accion: Accion, rol: str) -> Estado:
    """Devuelve el estado al que lleva la acción, o lanza un error de negocio.

    - TransicionInvalida: esa acción no existe en ese estado (HTTP 409).
    - RolNoAutorizado: existe, pero ese rol no puede pedirla (HTTP 403).
    """
    transicion = TRANSICIONES.get((Estado(estado), Accion(accion)))
    if transicion is None:
        raise TransicionInvalida(
            f"Una solicitud en estado '{estado}' no admite la acción '{accion}'.",
            detalles={"estado": str(estado), "accion": str(accion)},
        )
    if str(rol) not in transicion.roles:
        raise RolNoAutorizado(
            f"El rol '{rol}' no puede '{accion}' una solicitud en estado '{estado}'.",
            detalles={"estado": str(estado), "accion": str(accion), "rol": str(rol)},
        )
    return transicion.destino


def acciones_disponibles(estado: Estado, rol: str) -> frozenset[Accion]:
    """Qué puede hacer ese rol en ese estado. Sirve para que la app sepa qué botones mostrar."""
    return frozenset(
        accion
        for (origen, accion), transicion in TRANSICIONES.items()
        if origen == estado and str(rol) in transicion.roles
    )


def accion_de_resolucion(resultado: ResultadoDisputa) -> Accion:
    """Operaciones resuelve una disputa con cobro total, parcial o nulo."""
    if ResultadoDisputa(resultado) is ResultadoDisputa.NULO:
        return Accion.RESOLVER_SIN_COBRO
    return Accion.RESOLVER_CON_COBRO
