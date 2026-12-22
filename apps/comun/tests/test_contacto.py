"""Pruebas del filtro de datos de contacto. No necesitan Django."""

import pytest

from apps.comun.contacto import ContactoNoPermitido, contiene_contacto, exigir_sin_contacto


@pytest.mark.parametrize(
    "texto",
    [
        "Llámame al 987654321",
        "mi número es 987 654 321",
        "987-654-321",
        "9.8.7.6.5.4.3.2.1",
        "fijo 4567890",
        "escríbeme por WhatsApp",
        "te paso mi wasap",
        "háblame al wsp",
        "búscame en Telegram",
        "mira https://mipagina.com/fotos",
        "entra a www.gasfiteros.pe",
        "mi página es gasfitero-lima.com",
        "jorge@correo.pe",
    ],
)
def test_detecta_datos_de_contacto(texto):
    assert contiene_contacto(texto) is True
    with pytest.raises(ContactoNoPermitido) as error:
        exigir_sin_contacto(texto)
    assert error.value.codigo == "contacto_no_permitido"


@pytest.mark.parametrize(
    "texto",
    [
        "Fuga de agua bajo el lavadero de la cocina",
        "Son 3 ambientes y 2 baños, piso 12",
        "Tubería de PVC de 1/2 pulgada, unos 15 metros",
        "El equipo es de 12000 BTU",  # cinco dígitos no son un teléfono
        "Puedo el jueves 15 entre las 8 y las 12",
        "Cuesta S/ 120.50 el repuesto",
        "",
    ],
)
def test_deja_pasar_el_texto_normal(texto):
    assert contiene_contacto(texto) is False
    assert exigir_sin_contacto(texto) == texto


def test_devuelve_el_texto_sin_espacios_sobrantes():
    assert exigir_sin_contacto("  Llevo repuesto.  ") == "Llevo repuesto."
    assert exigir_sin_contacto(None) == ""
