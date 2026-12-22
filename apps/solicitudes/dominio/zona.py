"""Zona de un servicio. Hoy la zona es el distrito: un técnico ve y cotiza lo de su distrito."""

import unicodedata


def clave_de_distrito(distrito: str) -> str:
    """El distrito sin tildes, en minúsculas y con espacios simples.

    "Jesús  María" y "jesus maria" dan la misma clave: sirve para comparar lo que
    escribieron dos personas distintas.
    """
    sin_tildes = "".join(
        letra
        for letra in unicodedata.normalize("NFKD", distrito)
        if not unicodedata.combining(letra)
    )
    return " ".join(sin_tildes.casefold().split())


def misma_zona(distrito_a: str, distrito_b: str) -> bool:
    clave_a, clave_b = clave_de_distrito(distrito_a), clave_de_distrito(distrito_b)
    return bool(clave_a) and clave_a == clave_b


def limpiar_distrito(distrito: str | None) -> str:
    """Quita espacios sobrantes; el texto se guarda como lo escribió el cliente."""
    return " ".join((distrito or "").split())
