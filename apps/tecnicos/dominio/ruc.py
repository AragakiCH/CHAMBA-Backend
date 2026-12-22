"""RUC 10: el RUC de una persona natural. Todo técnico de CHAMBA emite boletas con el suyo.

Tiene 11 dígitos: "10", el DNI y un dígito verificador.
"""

from .errores import RucInvalido

PREFIJO_PERSONA_NATURAL = "10"
_PESOS = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)


def digito_verificador(diez_digitos: str) -> int:
    """Dígito verificador de un RUC, según el algoritmo de SUNAT (módulo 11)."""
    suma = sum(int(digito) * peso for digito, peso in zip(diez_digitos, _PESOS, strict=True))
    resto = 11 - suma % 11
    return {10: 0, 11: 1}.get(resto, resto)


def ruc10_de(dni: str) -> str:
    """El RUC 10 que le corresponde a un DNI."""
    base = f"{PREFIJO_PERSONA_NATURAL}{dni}"
    return f"{base}{digito_verificador(base)}"


def validar_ruc10(ruc: str, *, dni: str) -> str:
    """Devuelve el RUC limpio, o lanza RucInvalido si no es el RUC 10 de ese DNI."""
    limpio = "".join(c for c in ruc if c not in " -.")
    if not limpio.isdigit() or len(limpio) != 11:
        raise RucInvalido("El RUC tiene 11 dígitos.")
    if not limpio.startswith(PREFIJO_PERSONA_NATURAL):
        raise RucInvalido("Debe ser un RUC 10, el de persona natural.")
    if limpio != ruc10_de(limpio[2:10]):
        raise RucInvalido("El RUC no es válido: revisa los dígitos.")
    if limpio[2:10] != dni:
        raise RucInvalido("El RUC no corresponde a tu DNI.")
    return limpio
