"""Filtro de datos de contacto. Python puro.

Antes del match nadie comparte teléfonos, WhatsApp ni enlaces: el cliente y el técnico se
conocen dentro de CHAMBA y los datos de contacto se liberan cuando el cliente elige una
oferta. Este filtro revisa todo texto libre que viaja entre ambos antes de ese momento.
"""

import re

from .errores import ReglaIncumplida

# Siete dígitos seguidos, aunque vengan separados por espacios, puntos o guiones: "987 654 321".
_TELEFONO = re.compile(r"\d(?:[\s.\-]?\d){6}")
_MENSAJERIA = re.compile(r"whats\s?app|wasap|wsp|telegram", re.IGNORECASE)
_ENLACE = re.compile(r"https?://|www\.|\b[\w-]+\.(?:com|pe|net|org|io|me)\b", re.IGNORECASE)
_CORREO = re.compile(r"[\w.+-]+@[\w-]+\.\w+")


class ContactoNoPermitido(ReglaIncumplida):
    codigo = "contacto_no_permitido"

    def __init__(self) -> None:
        super().__init__(
            "Por seguridad, no se comparten teléfonos, WhatsApp ni enlaces antes del match. "
            "Los datos de contacto se liberan al aceptar la oferta."
        )


def contiene_contacto(texto: str) -> bool:
    """True si el texto trae un teléfono, una app de mensajería, un enlace o un correo."""
    return any(patron.search(texto) for patron in (_TELEFONO, _MENSAJERIA, _ENLACE, _CORREO))


def exigir_sin_contacto(texto: str | None) -> str:
    """Devuelve el texto sin espacios sobrantes, o lanza ContactoNoPermitido."""
    limpio = (texto or "").strip()
    if contiene_contacto(limpio):
        raise ContactoNoPermitido()
    return limpio
