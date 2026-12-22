"""Fotos de una solicitud: quién sube cuál y en qué momento del servicio."""

from enum import StrEnum

from apps.comun.archivos import IMAGENES
from apps.comun.roles import Rol

from .errores import DemasiadasFotos, FotoNoPermitida
from .estados import ESTADOS_ABIERTOS, ESTADOS_EN_CURSO, Estado

FORMATOS = IMAGENES
# Valor propuesto: fotos que se aceptan en un solo envío.
MAX_FOTOS_POR_ENVIO = 5


class Momento(StrEnum):
    PROBLEMA = "problema"  # la sube el cliente al pedir o al actualizar
    ANTES = "antes"  # la sube el técnico al llegar
    DESPUES = "despues"  # la sube el técnico al cerrar; sin ella no puede terminar


# Momento -> (rol que la sube, estados en que se acepta).
_REGLAS: dict[Momento, tuple[Rol, frozenset[Estado]]] = {
    Momento.PROBLEMA: (Rol.CLIENTE, ESTADOS_ABIERTOS),
    Momento.ANTES: (Rol.TECNICO, frozenset({Estado.LLEGO, Estado.EN_TRABAJO})),
    Momento.DESPUES: (Rol.TECNICO, frozenset({Estado.EN_TRABAJO})),
}

# Las fotos del trabajo las sube el técnico asignado.
MOMENTOS_DEL_TECNICO = (Momento.ANTES, Momento.DESPUES)


def exigir_cantidad(cantidad: int) -> None:
    if cantidad > MAX_FOTOS_POR_ENVIO:
        raise DemasiadasFotos(
            f"Sube como máximo {MAX_FOTOS_POR_ENVIO} fotos por envío.",
            detalles={"maximo": MAX_FOTOS_POR_ENVIO},
        )


def exigir_momento_permitido(
    momento: Momento | str, *, rol: Rol | str, estado: Estado | str
) -> None:
    """Guarda de las fotos: cada momento tiene su actor y su etapa del servicio."""
    quien, estados = _REGLAS[Momento(momento)]
    if str(rol) != quien.value or Estado(estado) not in estados:
        raise FotoNoPermitida(
            f"La foto de '{momento}' no se puede subir ahora.",
            detalles={"momento": str(momento), "estado": str(estado)},
        )


def visible_en_el_radar(momento: Momento | str, estado: Estado | str) -> bool:
    """Antes del match, los técnicos que pueden ofertar solo ven las fotos del problema."""
    return Momento(momento) is Momento.PROBLEMA and Estado(estado) in ESTADOS_ABIERTOS


def visible_para_el_tecnico_asignado(estado: Estado | str) -> bool:
    """El técnico asignado ve todas las fotos mientras el servicio sigue en curso."""
    return Estado(estado) in ESTADOS_EN_CURSO or Estado(estado) is Estado.EN_DISPUTA
