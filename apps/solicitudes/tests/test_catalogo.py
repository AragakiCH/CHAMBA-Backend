"""Pruebas del catálogo de oficios."""

import pytest

from apps.solicitudes import selectors

pytestmark = pytest.mark.django_db


def test_las_categorias_se_ven_sin_sesion(cliente_http):
    respuesta = cliente_http.get("/api/v1/categorias")
    assert respuesta.status_code == 200
    # Las seis del simulador, cargadas por la migración y ordenadas por nombre.
    assert respuesta.json() == [
        {"slug": "aire", "nombre": "Aire acond.", "asistente": "Juan"},
        {"slug": "cerrajeria", "nombre": "Cerrajería", "asistente": "Don Carlos"},
        {"slug": "electricidad", "nombre": "Electricidad", "asistente": "Juan"},
        {"slug": "gasfiteria", "nombre": "Gasfitería", "asistente": "Juan"},
        {"slug": "limpieza", "nombre": "Limpieza", "asistente": "Rosita"},
        {"slug": "pintura", "nombre": "Pintura", "asistente": "Don Carlos"},
    ]


def test_el_catalogo_no_se_edita_por_la_api(cliente_http):
    assert cliente_http.post("/api/v1/categorias", {"slug": "magia"}).status_code in (401, 405)


def test_buscar_categorias_por_slug_ignora_las_que_no_existen():
    encontradas = selectors.categorias_por_slug(["pintura", "astrologia", "pintura"])
    assert [c.slug for c in encontradas] == ["pintura"]
