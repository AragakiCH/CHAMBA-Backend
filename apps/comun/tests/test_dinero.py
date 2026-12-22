"""Pruebas del manejo de dinero. No tocan la base de datos."""

from decimal import Decimal

import pytest

from apps.comun.dinero import a_centimos, a_soles, aplicar_tasa, formatear, redondear


def test_redondea_la_mitad_hacia_arriba():
    assert redondear(Decimal("121.5")) == 122
    assert redondear(Decimal("122.5")) == 123  # round() de Python daría 122
    assert redondear(Decimal("121.4999")) == 121
    assert redondear(Decimal("0")) == 0


def test_redondear_solo_acepta_decimal():
    with pytest.raises(TypeError):
        redondear(121.5)


@pytest.mark.parametrize(
    ("soles", "centimos"),
    [("105.93", 10_593), (Decimal("0.01"), 1), (90, 9_000), ("1120", 112_000), ("0.005", 1)],
)
def test_a_centimos(soles, centimos):
    assert a_centimos(soles) == centimos


@pytest.mark.parametrize("valor", [105.93, None, True])
def test_a_centimos_no_acepta_float(valor):
    with pytest.raises(TypeError):
        a_centimos(valor)


def test_a_soles_siempre_con_dos_decimales():
    assert a_soles(10_593) == Decimal("105.93")
    assert str(a_soles(9_000)) == "90.00"


def test_ida_y_vuelta():
    for centimos in (0, 1, 99, 10_593, 70_000, 12_345_678):
        assert a_centimos(a_soles(centimos)) == centimos


def test_aplicar_tasa():
    assert aplicar_tasa(1_350, Decimal("0.18")) == 243
    assert aplicar_tasa(675, Decimal("0.18")) == 122  # 121.5 sube


def test_aplicar_tasa_exige_tipos_exactos():
    with pytest.raises(TypeError):
        aplicar_tasa(1_350, 0.18)
    with pytest.raises(TypeError):
        aplicar_tasa(13.5, Decimal("0.18"))


def test_formatear():
    assert formatear(10_593) == "S/ 105.93"
    assert formatear(112_000) == "S/ 1,120.00"
    assert formatear(0) == "S/ 0.00"
