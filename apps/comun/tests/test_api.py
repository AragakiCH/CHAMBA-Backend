"""Pruebas del endpoint de salud, del contrato OpenAPI y de la forma de los errores."""

import pytest
from django.http import Http404
from rest_framework.exceptions import NotAuthenticated, ValidationError
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory
from rest_framework.views import APIView

from apps.comun.api.errores import manejar_excepcion
from apps.comun.errores import (
    Conflicto,
    DemasiadasSolicitudes,
    ErrorDeDominio,
    NoAutenticado,
    NoEncontrado,
    NoPermitido,
    ReglaIncumplida,
)


# ------------------------------------------------------------------ salud
@pytest.mark.django_db
def test_salud_responde_sin_iniciar_sesion(cliente_http):
    respuesta = cliente_http.get("/api/v1/salud")
    assert respuesta.status_code == 200
    assert respuesta.json() == {"estado": "ok", "base_de_datos": True, "version": "0.1.0"}


def test_salud_avisa_si_no_llega_a_la_base(cliente_http, monkeypatch):
    monkeypatch.setattr("apps.comun.api.views._base_de_datos_responde", lambda: False)
    respuesta = cliente_http.get("/api/v1/salud")
    assert respuesta.status_code == 503
    assert respuesta.json()["estado"] == "degradado"


# ------------------------------------------------------------------ contrato
def test_el_contrato_openapi_incluye_salud(cliente_http):
    respuesta = cliente_http.get("/api/schema/", {"format": "json"})
    assert respuesta.status_code == 200
    contrato = respuesta.json()
    assert contrato["info"]["title"] == "CHAMBA API"
    assert "/api/v1/salud" in contrato["paths"]


# ------------------------------------------------------------------ errores
class TransicionDePrueba(Conflicto):
    codigo = "transicion_invalida"


@pytest.mark.parametrize(
    ("error", "estado_http"),
    [
        (NoAutenticado("no"), 401),
        (NoPermitido("no"), 403),
        (NoEncontrado("no"), 404),
        (Conflicto("no"), 409),
        (TransicionDePrueba("no"), 409),
        (ReglaIncumplida("no"), 422),
        (DemasiadasSolicitudes("no"), 429),
        (ErrorDeDominio("no"), 400),
    ],
)
def test_cada_categoria_de_error_tiene_su_codigo_http(error, estado_http):
    assert manejar_excepcion(error, {}).status_code == estado_http


def test_un_error_de_dominio_sale_con_codigo_mensaje_y_detalles():
    error = TransicionDePrueba("No se puede terminar.", detalles={"estado": "asignada"})
    respuesta = manejar_excepcion(error, {})
    assert respuesta.data == {
        "codigo": "transicion_invalida",
        "mensaje": "No se puede terminar.",
        "detalles": {"estado": "asignada"},
    }


def test_los_errores_de_validacion_tienen_la_misma_forma():
    respuesta = manejar_excepcion(ValidationError({"neto": ["Obligatorio."]}), {})
    assert respuesta.status_code == 400
    assert respuesta.data["codigo"] == "validacion"
    assert respuesta.data["detalles"] == {"neto": ["Obligatorio."]}


def test_los_errores_de_drf_tienen_la_misma_forma():
    respuesta = manejar_excepcion(NotAuthenticated(), {})
    assert respuesta.status_code == 401
    assert respuesta.data["codigo"] == "not_authenticated"
    assert respuesta.data["detalles"] is None


def test_el_404_de_django_tiene_la_misma_forma():
    respuesta = manejar_excepcion(Http404(), {})
    assert respuesta.status_code == 404
    assert respuesta.data["codigo"] == "no_encontrado"


def test_un_error_no_previsto_no_se_disfraza():
    assert manejar_excepcion(RuntimeError("bug"), {}) is None


class VistaProtegida(APIView):
    """Una vista cualquiera, sin declarar permisos: hereda el cierre por defecto."""

    def get(self, request):
        return Response({"secreto": True})


def test_por_defecto_toda_ruta_exige_sesion():
    respuesta = VistaProtegida.as_view()(APIRequestFactory().get("/cualquiera"))
    assert respuesta.status_code == 401
    assert respuesta.data["codigo"] == "not_authenticated"
    assert set(respuesta.data) == {"codigo", "mensaje", "detalles"}
