"""Pruebas del dominio de ofertas. Python puro: no usan base de datos ni Django."""

import pytest

from apps.ofertas.dominio import reglas
from apps.ofertas.dominio.errores import (
    AmpliacionYaRespondida,
    ConceptoRequerido,
    LlegadaInvalida,
    MontoDeOfertaInvalido,
    OfertaDesactualizada,
    OfertaNoVigente,
    OfertaYaEstaAlDia,
)
from apps.ofertas.dominio.estados import (
    ACTIVAS,
    ELEGIBLES,
    EN_SUBASTA,
    EstadoAmpliacion,
    EstadoOferta,
    al_confirmar,
    al_responder,
    exigir_elegible,
)


def elegir(estado: str, *, oferta: int = 2, solicitud: int = 2) -> None:
    exigir_elegible(estado, version_de_la_oferta=oferta, version_de_la_solicitud=solicitud)


# ------------------------------------------------------------------ estados de una oferta
def test_los_grupos_de_estados():
    assert {e.value for e in ELEGIBLES} == {"vigente", "confirmada"}
    assert {e.value for e in EN_SUBASTA} == {"vigente", "confirmada", "desactualizada"}
    assert {e.value for e in ACTIVAS} == {"vigente", "confirmada", "desactualizada", "elegida"}
    assert EstadoOferta.DESCARTADA not in ACTIVAS


@pytest.mark.parametrize("estado", ["vigente", "confirmada"])
def test_se_elige_una_oferta_al_dia(estado):
    elegir(estado)


def test_no_se_elige_una_oferta_desactualizada():
    with pytest.raises(OfertaDesactualizada) as error:
        elegir("desactualizada", oferta=1, solicitud=2)
    assert error.value.codigo == "oferta_desactualizada"


def test_la_version_manda_aunque_el_estado_diga_vigente():
    """Doble seguro: una oferta de otra versión no se elige, diga lo que diga su estado."""
    with pytest.raises(OfertaDesactualizada):
        elegir("vigente", oferta=1, solicitud=2)


@pytest.mark.parametrize("estado", ["elegida", "descartada"])
def test_no_se_elige_una_oferta_que_ya_salio_de_la_subasta(estado):
    with pytest.raises(OfertaNoVigente) as error:
        elegir(estado)
    assert error.value.detalles == {"estado": estado}


def test_confirmar_una_oferta_desactualizada_la_deja_confirmada():
    assert al_confirmar("desactualizada") is EstadoOferta.CONFIRMADA


@pytest.mark.parametrize("estado", ["vigente", "confirmada"])
def test_no_hay_nada_que_confirmar_si_ya_esta_al_dia(estado):
    with pytest.raises(OfertaYaEstaAlDia):
        al_confirmar(estado)


@pytest.mark.parametrize("estado", ["elegida", "descartada"])
def test_no_se_confirma_una_oferta_fuera_de_la_subasta(estado):
    with pytest.raises(OfertaNoVigente):
        al_confirmar(estado)


# ------------------------------------------------------------------ ampliaciones
def test_el_cliente_aprueba_o_rechaza_una_ampliacion_pendiente():
    assert al_responder("pendiente", aprobada=True) is EstadoAmpliacion.APROBADA
    assert al_responder("pendiente", aprobada=False) is EstadoAmpliacion.RECHAZADA


@pytest.mark.parametrize("estado", ["aprobada", "rechazada"])
def test_una_ampliacion_se_responde_una_sola_vez(estado):
    with pytest.raises(AmpliacionYaRespondida):
        al_responder(estado, aprobada=True)


# ------------------------------------------------------------------ reglas
@pytest.mark.parametrize("neto", [reglas.NETO_MINIMO, 10_000, reglas.NETO_MAXIMO])
def test_netos_validos(neto):
    reglas.exigir_neto(neto)


@pytest.mark.parametrize(
    "neto", [0, -100, reglas.NETO_MINIMO - 1, reglas.NETO_MAXIMO + 1, 100.5, True]
)
def test_netos_invalidos(neto):
    with pytest.raises(MontoDeOfertaInvalido):
        reglas.exigir_neto(neto)


@pytest.mark.parametrize("minutos", [1, 30, reglas.LLEGADA_MAXIMA_MIN])
def test_llegadas_validas(minutos):
    reglas.exigir_llegada(minutos)


@pytest.mark.parametrize("minutos", [0, -5, reglas.LLEGADA_MAXIMA_MIN + 1])
def test_llegadas_invalidas(minutos):
    with pytest.raises(LlegadaInvalida):
        reglas.exigir_llegada(minutos)


def test_el_concepto_de_la_ampliacion_es_obligatorio():
    assert reglas.exigir_concepto("  Cambiar   la llave de paso ") == "Cambiar la llave de paso"
    for vacio in ("", "   ", None):
        with pytest.raises(ConceptoRequerido):
            reglas.exigir_concepto(vacio)
