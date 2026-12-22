"""Pruebas de las reglas para aceptar un archivo subido. No necesitan Django."""

import pytest

from apps.comun.archivos import (
    IMAGENES,
    JPG,
    MAXIMO_BYTES,
    PDF,
    PNG,
    ArchivoInvalido,
    tipo_de_contenido,
    validar,
)

CABECERA_JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 12
CABECERA_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 8
CABECERA_PDF = b"%PDF-1.7\n" + b"\x00" * 7
TODOS = (JPG, PNG, PDF)


@pytest.mark.parametrize(
    ("nombre", "cabecera", "formato"),
    [
        ("dni.jpg", CABECERA_JPG, JPG),
        ("DNI.JPEG", CABECERA_JPG, JPG),  # .jpeg y las mayúsculas valen
        ("selfie.png", CABECERA_PNG, PNG),
        ("cul.pdf", CABECERA_PDF, PDF),
    ],
)
def test_acepta_los_formatos_admitidos(nombre, cabecera, formato):
    assert validar(nombre=nombre, tamano=1024, cabecera=cabecera, permitidos=TODOS) == formato


def test_rechaza_una_extension_no_permitida():
    with pytest.raises(ArchivoInvalido) as error:
        validar(nombre="cul.pdf", tamano=1024, cabecera=CABECERA_PDF, permitidos=IMAGENES)
    assert error.value.detalles == {"permitidos": ["jpg", "png"]}


@pytest.mark.parametrize("nombre", ["virus.exe", "sin_extension", ""])
def test_rechaza_nombres_que_no_son_de_un_formato_admitido(nombre):
    with pytest.raises(ArchivoInvalido):
        validar(nombre=nombre, tamano=1024, cabecera=CABECERA_JPG, permitidos=TODOS)


def test_rechaza_un_archivo_vacio():
    with pytest.raises(ArchivoInvalido):
        validar(nombre="dni.jpg", tamano=0, cabecera=b"", permitidos=TODOS)


def test_rechaza_un_archivo_demasiado_pesado():
    validar(nombre="dni.jpg", tamano=MAXIMO_BYTES, cabecera=CABECERA_JPG, permitidos=TODOS)
    with pytest.raises(ArchivoInvalido) as error:
        validar(nombre="dni.jpg", tamano=MAXIMO_BYTES + 1, cabecera=CABECERA_JPG, permitidos=TODOS)
    assert error.value.detalles == {"maximo_bytes": MAXIMO_BYTES}


def test_no_se_fia_de_la_extension():
    """Un PDF renombrado a .jpg no pasa: se mira el contenido."""
    with pytest.raises(ArchivoInvalido):
        validar(nombre="dni.jpg", tamano=1024, cabecera=CABECERA_PDF, permitidos=TODOS)


def test_el_error_es_una_regla_incumplida():
    with pytest.raises(ArchivoInvalido) as error:
        validar(nombre="dni.gif", tamano=10, cabecera=b"GIF89a", permitidos=TODOS)
    assert error.value.codigo == "archivo_invalido"


@pytest.mark.parametrize(
    ("nombre", "tipo"),
    [
        ("a/b/dni.jpg", "image/jpeg"),
        ("foto.png", "image/png"),
        ("cul.pdf", "application/pdf"),
        ("raro.bin", "application/octet-stream"),
    ],
)
def test_tipo_de_contenido(nombre, tipo):
    assert tipo_de_contenido(nombre) == tipo
