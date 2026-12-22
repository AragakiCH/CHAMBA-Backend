"""Reglas para aceptar un archivo subido. Python puro.

No se confía en el nombre ni en el tipo que declara la app: se revisan la extensión, el
tamaño y los primeros bytes del contenido, que delatan el formato real.
"""

from collections.abc import Iterable

from .errores import ReglaIncumplida

MAXIMO_BYTES = 8 * 1024 * 1024  # 8 MB: valor propuesto
BYTES_DE_CABECERA = 16  # cuántos bytes hay que leer para reconocer el formato

JPG, PNG, PDF = "jpg", "png", "pdf"
IMAGENES = (JPG, PNG)

_FIRMAS = {
    JPG: b"\xff\xd8\xff",
    PNG: b"\x89PNG\r\n\x1a\n",
    PDF: b"%PDF-",
}
_TIPOS_DE_CONTENIDO = {JPG: "image/jpeg", PNG: "image/png", PDF: "application/pdf"}


class ArchivoInvalido(ReglaIncumplida):
    codigo = "archivo_invalido"


def validar(*, nombre: str, tamano: int, cabecera: bytes, permitidos: Iterable[str]) -> str:
    """Devuelve el formato del archivo ("jpg", "png" o "pdf") o lanza ArchivoInvalido.

    `cabecera` son los primeros BYTES_DE_CABECERA bytes del contenido.
    """
    permitidos = tuple(permitidos)
    extension = nombre.rsplit(".", 1)[-1].lower() if "." in nombre else ""
    if extension == "jpeg":
        extension = JPG

    if extension not in permitidos:
        raise ArchivoInvalido(
            f"Formato no admitido. Sube un archivo {' o '.join(permitidos)}.",
            detalles={"permitidos": list(permitidos)},
        )
    if tamano <= 0:
        raise ArchivoInvalido("El archivo está vacío.")
    if tamano > MAXIMO_BYTES:
        raise ArchivoInvalido(
            f"El archivo pesa más de {MAXIMO_BYTES // (1024 * 1024)} MB.",
            detalles={"maximo_bytes": MAXIMO_BYTES},
        )
    if not cabecera.startswith(_FIRMAS[extension]):
        raise ArchivoInvalido(f"El contenido no es un {extension} válido.")
    return extension


def validar_subida(archivo, permitidos: Iterable[str]) -> str:
    """Valida un archivo recién subido y devuelve su extensión.

    `archivo` es lo que entrega el framework: tiene nombre, tamaño y se puede leer.
    """
    cabecera = archivo.read(BYTES_DE_CABECERA)
    archivo.seek(0)
    return validar(
        nombre=archivo.name or "", tamano=archivo.size, cabecera=cabecera, permitidos=permitidos
    )


def tipo_de_contenido(nombre: str) -> str:
    """El Content-Type con el que se devuelve un archivo ya validado."""
    extension = nombre.rsplit(".", 1)[-1].lower() if "." in nombre else ""
    return _TIPOS_DE_CONTENIDO.get(extension, "application/octet-stream")
