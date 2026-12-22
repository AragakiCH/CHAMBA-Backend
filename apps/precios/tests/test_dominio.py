"""Pruebas del motor de precios. No tocan la base de datos."""

from dataclasses import replace
from decimal import Decimal
from types import MappingProxyType

import pytest

from apps.precios.dominio import (
    PARAMETROS_DEL_SIMULADOR,
    Modo,
    MontoInvalido,
    Nivel,
    NivelDesconocido,
    aporte_consumo,
    costo_fiscal,
    cotizar,
    cuota_nrus,
    partir_boletas,
    total_solicitud,
)


# ------------------------------------------------------------------ cotizar, B2C
def test_b2c_pro_el_ejemplo_de_105_93():
    q = cotizar(9_000, Nivel.PRO)
    assert q.neto == 9_000
    assert q.tarifa == 1_350  # 15 % de S/ 90
    assert q.igv == 243  # 18 % de la tarifa, no del neto
    assert q.total == 10_593
    assert q.fiscal == 0
    assert q.detraccion == 0
    assert q.markup == Decimal("0.15")


@pytest.mark.parametrize(
    ("nivel", "tarifa"),
    [(Nivel.BASE, 2_000), (Nivel.PRO, 1_500), (Nivel.ELITE, 1_000)],
)
def test_a_mas_nivel_menos_comision(nivel, tarifa):
    assert cotizar(10_000, nivel).tarifa == tarifa


def test_el_nivel_tambien_llega_como_texto():
    assert cotizar(10_000, "pro") == cotizar(10_000, Nivel.PRO)


def test_el_empate_de_medio_centimo_sube():
    # Tarifa S/ 6.75; su IGV exacto es 1.215. El simulador muestra 1.21 por error binario.
    q = cotizar(4_500, Nivel.PRO)
    assert q.igv == 122
    assert q.total == 4_500 + 675 + 122


def test_la_billetera_solo_alcanza_la_tarifa_y_su_igv():
    q = cotizar(9_000, Nivel.PRO)
    assert q.tarifa_con_igv == 1_350 + 243


def test_neto_cero():
    q = cotizar(0, Nivel.BASE)
    assert (q.tarifa, q.igv, q.total) == (0, 0, 0)


# ------------------------------------------------------------------ cotizar, PSI
def test_psi_suma_el_costo_fiscal_y_cobra_igv_sobre_todo():
    q = cotizar(100_000, Nivel.PRO, Modo.PSI)
    assert q.tarifa == 15_000
    assert q.fiscal == 11_111  # 1000 x 0.10 / 0.90
    assert q.igv == 22_700  # 18 % de 1 261.11
    assert q.total == 100_000 + 15_000 + 11_111 + 22_700
    assert q.detraccion == 17_857  # 12 % del total, porque pasa de S/ 700


def test_psi_sin_detraccion_bajo_el_umbral():
    q = cotizar(10_000, Nivel.PRO, Modo.PSI)
    assert q.total < 70_000
    assert q.detraccion == 0


def test_la_detraccion_empieza_en_el_umbral_exacto():
    # Con el umbral puesto en el total exacto, la detracción ya aplica (como en core.js).
    total = cotizar(40_000, Nivel.PRO, Modo.PSI).total
    en_el_umbral = replace(PARAMETROS_DEL_SIMULADOR, detraccion_desde=total)
    sobre_el_umbral = replace(PARAMETROS_DEL_SIMULADOR, detraccion_desde=total + 1)
    assert cotizar(40_000, Nivel.PRO, Modo.PSI, en_el_umbral).detraccion > 0
    assert cotizar(40_000, Nivel.PRO, Modo.PSI, sobre_el_umbral).detraccion == 0


def test_costo_fiscal():
    assert costo_fiscal(90_000) == 10_000
    assert costo_fiscal(0) == 0
    regimen_general = replace(PARAMETROS_DEL_SIMULADOR, renta_psi=Decimal("0.295"))
    assert costo_fiscal(100_000, regimen_general) == 41_844  # 1000 x 0.295 / 0.705


# ------------------------------------------------------------------ parámetros
def test_un_cambio_de_markup_no_toca_los_valores_por_defecto():
    promocion = replace(
        PARAMETROS_DEL_SIMULADOR,
        version=2,
        markup=MappingProxyType({**PARAMETROS_DEL_SIMULADOR.markup, Nivel.PRO: Decimal("0.12")}),
    )
    assert cotizar(10_000, Nivel.PRO, parametros=promocion).tarifa == 1_200
    assert cotizar(10_000, Nivel.PRO).tarifa == 1_500


def test_los_parametros_no_se_pueden_modificar():
    with pytest.raises(AttributeError):
        PARAMETROS_DEL_SIMULADOR.igv = Decimal("0.10")
    with pytest.raises(TypeError):
        PARAMETROS_DEL_SIMULADOR.markup[Nivel.PRO] = Decimal("0")


# ------------------------------------------------------------------ validación
@pytest.mark.parametrize("neto", [-1, 90.0, "9000", None, True, Decimal("9000")])
def test_el_neto_va_en_centimos_enteros_y_no_negativos(neto):
    with pytest.raises(MontoInvalido):
        cotizar(neto, Nivel.PRO)


def test_nivel_desconocido():
    with pytest.raises(NivelDesconocido):
        cotizar(9_000, "master")


def test_nivel_sin_markup_en_los_parametros():
    sin_elite = replace(
        PARAMETROS_DEL_SIMULADOR, markup=MappingProxyType({Nivel.PRO: Decimal("0.15")})
    )
    with pytest.raises(NivelDesconocido):
        cotizar(9_000, Nivel.ELITE, parametros=sin_elite)


def test_modo_desconocido():
    with pytest.raises(ValueError):
        cotizar(9_000, Nivel.PRO, "b2b")


# ------------------------------------------------------------------ total_solicitud
def test_las_ampliaciones_aprobadas_suben_el_neto():
    resultado = total_solicitud(100_000, [20_000, 5_000], Nivel.PRO)
    assert resultado.ampliaciones_neto == 25_000
    assert resultado.cotizacion == cotizar(125_000, Nivel.PRO)
    assert resultado.base == cotizar(100_000, Nivel.PRO)


def test_sin_ampliaciones_el_total_es_el_de_la_oferta():
    resultado = total_solicitud(9_000, [], Nivel.PRO)
    assert resultado.ampliaciones_neto == 0
    assert resultado.cotizacion == resultado.base


def test_una_ampliacion_negativa_no_se_acepta():
    with pytest.raises(MontoInvalido):
        total_solicitud(9_000, [-500], Nivel.PRO)


# ------------------------------------------------------------------ boletas
def test_hasta_el_tope_va_una_sola_boleta():
    assert partir_boletas(0) == [0]
    assert partir_boletas(69_999) == [69_999]
    assert partir_boletas(70_000) == [70_000]


def test_sobre_el_tope_se_parte_en_boletas_iguales():
    assert partir_boletas(70_001) == [35_000, 35_001]
    assert partir_boletas(100_000) == [50_000, 50_000]
    assert partir_boletas(150_000) == [50_000, 50_000, 50_000]
    assert partir_boletas(140_000) == [70_000, 70_000]


def test_ninguna_boleta_pasa_del_tope():
    # core.js devuelve [699.99, 699.99, 700.01] para S/ 2 099.99.
    assert partir_boletas(209_999) == [69_999, 70_000, 70_000]
    for monto in range(70_000, 500_000, 37):
        partes = partir_boletas(monto)
        assert sum(partes) == monto
        assert max(partes) <= 70_000
        assert len(partes) == -(-monto // 70_000)


def test_sin_fraccionar_va_una_sola_boleta():
    sin_fraccionar = replace(PARAMETROS_DEL_SIMULADOR, fraccionar_boletas=False)
    assert partir_boletas(250_000, sin_fraccionar) == [250_000]


# ------------------------------------------------------------------ aporte y cuota
def test_aporte_por_consumo_del_uno_por_ciento():
    assert aporte_consumo(10_000) == 100
    assert aporte_consumo(1_593) == 16  # tarifa con IGV del ejemplo: 0.1593 -> 0.16
    assert aporte_consumo(70_000) == 700


def test_una_boleta_sobre_el_tope_no_genera_aporte():
    assert aporte_consumo(70_001) == 0


def test_cuota_del_nuevo_rus_por_tramo():
    assert cuota_nrus(0) == 2_000
    assert cuota_nrus(500_000) == 2_000
    assert cuota_nrus(500_001) == 5_000
    assert cuota_nrus(800_000) == 5_000


def test_sobre_el_tope_del_regimen_no_hay_cuota():
    assert cuota_nrus(800_001) is None
