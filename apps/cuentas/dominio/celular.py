"""El celular es la identidad del usuario, así que se guarda siempre en un solo formato.

Formato internacional (E.164), que es el que usa WhatsApp: +51987654321.
Por ahora solo se aceptan celulares del Perú: nueve dígitos que empiezan con 9.
"""

from .errores import CelularInvalido

CODIGO_DE_PAIS = "51"
LARGO_NACIONAL = 9


def normalizar(celular: str) -> str:
    """Lleva cualquier forma usual de escribir el número a +51987654321.

    Acepta "987654321", "987 654 321", "51987654321", "+51 987-654-321" y "0051987654321".
    """
    if not isinstance(celular, str):
        raise CelularInvalido("El celular debe ser un texto.")

    digitos = "".join(c for c in celular if c.isdigit())
    if digitos.startswith("00"):
        digitos = digitos[2:]
    if len(digitos) == len(CODIGO_DE_PAIS) + LARGO_NACIONAL and digitos.startswith(CODIGO_DE_PAIS):
        digitos = digitos[len(CODIGO_DE_PAIS) :]

    solo_caracteres_validos = all(c.isdigit() or c in " +-()" for c in celular)
    if not solo_caracteres_validos or len(digitos) != LARGO_NACIONAL or digitos[0] != "9":
        raise CelularInvalido("Escribe un celular del Perú: nueve dígitos que empiezan con 9.")
    return f"+{CODIGO_DE_PAIS}{digitos}"


def es_valido(celular: str) -> bool:
    try:
        normalizar(celular)
    except CelularInvalido:
        return False
    return True


def para_whatsapp(celular: str) -> str:
    """Meta pide el número con código de país y sin el signo +: 51987654321."""
    return normalizar(celular).lstrip("+")
