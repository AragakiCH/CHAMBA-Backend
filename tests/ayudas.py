"""Datos y ayudas que comparten las pruebas de varias apps. Sin Django al importar."""

# Punto de referencia: un domicilio en Lince, Lima.
LATITUD, LONGITUD = -12.0850, -77.0360

# Archivos mínimos: lo que se revisa de un archivo subido son sus primeros bytes.
JPG = b"\xff\xd8\xff\xe0" + b"contenido de una foto"
PNG = b"\x89PNG\r\n\x1a\n" + b"contenido de una imagen"
PDF = b"%PDF-1.7\n" + b"contenido de un documento"


def foto(nombre: str = "foto.jpg", contenido: bytes = JPG):
    """Un archivo como el que sube la app."""
    from django.core.files.uploadedfile import SimpleUploadedFile

    return SimpleUploadedFile(nombre, contenido)


def a_metros_al_norte(metros: float) -> dict:
    """Una posición GPS a esa distancia del domicilio de referencia, hacia el norte."""
    return {"latitud": LATITUD + metros / 111_320, "longitud": LONGITUD}
