"""Un técnico ejerce un oficio principal y hasta dos secundarios."""

from collections.abc import Iterable

from .errores import OficiosInvalidos

MAX_OFICIOS = 3


def validar_oficios(slugs: Iterable[str]) -> list[str]:
    """Devuelve los oficios sin repetidos y en el orden recibido: el primero es el principal."""
    unicos = list(dict.fromkeys(slugs))
    if not unicos:
        raise OficiosInvalidos("Elige al menos un oficio.")
    if len(unicos) > MAX_OFICIOS:
        raise OficiosInvalidos(f"Puedes elegir hasta {MAX_OFICIOS} oficios.")
    return unicos
