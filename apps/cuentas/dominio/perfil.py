"""Datos del perfil. El documento es obligatorio para pedir un servicio porque va en las boletas."""

from .errores import DocumentoInvalido

LARGO_DNI = 8
LARGO_RUC = 11


def normalizar_documento(documento: str) -> str:
    """Devuelve el DNI (8 dígitos) o el RUC (11 dígitos) sin espacios ni guiones."""
    limpio = "".join(c for c in documento if c not in " -.")
    if not limpio.isdigit() or len(limpio) not in (LARGO_DNI, LARGO_RUC):
        raise DocumentoInvalido("Escribe un DNI de 8 dígitos o un RUC de 11.")
    return limpio


def perfil_completo(*, nombre: str, documento: str) -> bool:
    """Con nombre y documento ya se puede emitir una boleta a nombre del usuario."""
    return bool(nombre.strip()) and bool(documento.strip())
