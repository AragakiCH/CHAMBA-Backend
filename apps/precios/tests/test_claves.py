"""Pruebas del catálogo de parámetros: tipos, validación y armado. No necesitan Django."""

from decimal import Decimal

import pytest

from apps.precios.dominio import PARAMETROS_DEL_SIMULADOR, ParametroInvalido
from apps.precios.dominio.claves import (
    CLAVES,
    construir,
    interpretar,
    normalizar,
    valores_por_defecto,
)


def test_los_valores_por_defecto_arman_los_parametros_del_simulador():
    assert construir(1, valores_por_defecto()) == PARAMETROS_DEL_SIMULADOR


def test_cada_valor_por_defecto_es_valido():
    for nombre, texto in valores_por_defecto().items():
        interpretar(nombre, texto)
    assert set(valores_por_defecto()) == set(CLAVES)


# ------------------------------------------------------------------ interpretar
@pytest.mark.parametrize(
    ("nombre", "texto", "valor"),
    [
        ("igv", "0.18", Decimal("0.18")),
        ("markup_pro", " 0.15 ", Decimal("0.15")),
        ("deducible_nrus", "0", Decimal("0")),
        ("tope_boleta", "70000", 70_000),
        ("fraccionar_boletas", "si", True),
        ("fraccionar_boletas", "Sí", True),
        ("fraccionar_boletas", "NO", False),
    ],
)
def test_interpretar(nombre, texto, valor):
    assert interpretar(nombre, texto) == valor


@pytest.mark.parametrize(
    ("nombre", "texto"),
    [
        ("igv", "18"),  # una tasa va entre 0 y 1: 18 % es 0.18
        ("igv", "1"),
        ("igv", "-0.1"),
        ("igv", "dieciocho"),
        ("igv", "NaN"),
        ("tope_boleta", "700.50"),  # los montos van en céntimos enteros
        ("tope_boleta", "-1"),
        ("tope_boleta", ""),
        ("fraccionar_boletas", "quizás"),
        ("comision_secreta", "0.5"),  # no existe
    ],
)
def test_interpretar_rechaza_valores_invalidos(nombre, texto):
    with pytest.raises(ParametroInvalido):
        interpretar(nombre, texto)


# ------------------------------------------------------------------ normalizar
@pytest.mark.parametrize(
    ("nombre", "texto", "guardado"),
    [
        ("markup_base", "0.20", "0.2"),
        ("markup_base", "0.200", "0.2"),
        ("deducible_nrus", "0.00", "0"),
        ("renta_psi", "0.295", "0.295"),
        ("tope_boleta", "070000", "70000"),
        ("fraccionar_boletas", "TRUE", "si"),
        ("fraccionar_boletas", "0", "no"),
    ],
)
def test_normalizar_deja_un_solo_texto_por_valor(nombre, texto, guardado):
    assert normalizar(nombre, texto) == guardado


# ------------------------------------------------------------------ construir
def test_construir_usa_los_valores_que_recibe():
    valores = {**valores_por_defecto(), "markup_pro": "0.12", "fraccionar_boletas": "no"}
    parametros = construir(7, valores)
    assert parametros.version == 7
    assert parametros.markup["pro"] == Decimal("0.12")
    assert parametros.markup["base"] == Decimal("0.20")
    assert parametros.fraccionar_boletas is False


def test_construir_exige_todas_las_claves():
    valores = valores_por_defecto()
    del valores["igv"]
    with pytest.raises(ParametroInvalido, match="igv"):
        construir(1, valores)


def test_la_categoria_2_del_nuevo_rus_va_por_encima_de_la_1():
    valores = {**valores_por_defecto(), "nrus_tramo_1_hasta": "900000"}
    with pytest.raises(ParametroInvalido):
        construir(1, valores)
