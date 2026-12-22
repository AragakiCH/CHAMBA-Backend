"""El backend contra el simulador: los valores esperados salen de ejecutar core.js.

valores_core_js.json se genera con generar_valores.mjs (ver su cabecera). Estas pruebas
recorren más de 3 000 cotizaciones y exigen que el dominio de Python dé lo mismo.

Hay dos diferencias conocidas y deliberadas, nunca mayores a un céntimo:

1. Empates de medio céntimo. core.js calcula con decimales binarios: 6.75 x 0.18 le da
   1.2149999999999999 y lo muestra como 1.21. El backend usa Decimal y redondea la
   mitad hacia arriba: 1.22. Cuando el valor exacto cae en un empate, el backend manda.

2. Orden del redondeo. core.js arrastra decimales y redondea solo al mostrar; el backend
   redondea cada componente y suma. Solo se nota en netos con céntimos y en la detracción.
"""

import json
from decimal import Decimal
from pathlib import Path

import pytest

from apps.precios.dominio import (
    PARAMETROS_DEL_SIMULADOR,
    Modo,
    Nivel,
    aporte_consumo,
    cotizar,
    cuota_nrus,
    partir_boletas,
    total_solicitud,
)

VALORES = json.loads((Path(__file__).parent / "valores_core_js.json").read_text(encoding="utf-8"))
TOPE = PARAMETROS_DEL_SIMULADOR.tope_boleta


def _es_empate(centimos_exactos: Decimal) -> bool:
    """True si el valor exacto queda justo a medio céntimo de dos enteros."""
    return centimos_exactos % 1 == Decimal("0.5")


def test_el_archivo_trae_todos_los_grupos():
    assert len(VALORES["cotizaciones"]) > 3000
    assert VALORES["cotizaciones_con_centimos"]
    assert VALORES["totales_de_solicitud"]
    assert VALORES["boletas"]
    assert VALORES["aportes"]
    assert VALORES["cuotas_nrus"]


def test_cotizaciones_con_neto_en_soles_enteros():
    """El caso normal: los técnicos ofertan en soles sin céntimos."""
    igv = PARAMETROS_DEL_SIMULADOR.igv
    empates = 0
    for neto, nivel, modo, tarifa, fiscal, igv_js, total_js, detraccion_js in VALORES[
        "cotizaciones"
    ]:
        caso = f"neto={neto} nivel={nivel} modo={modo}"
        q = cotizar(neto, Nivel(nivel), Modo(modo))

        # La comisión y el costo fiscal coinciden siempre.
        assert q.tarifa == tarifa, caso
        assert q.fiscal == fiscal, caso

        base_del_igv = q.tarifa if modo == "b2c" else q.neto + q.tarifa + q.fiscal
        if _es_empate(Decimal(base_del_igv) * igv):
            empates += 1
            assert abs(q.igv - igv_js) <= 1, caso
            assert abs(q.total - total_js) <= 1, caso
        else:
            assert q.igv == igv_js, caso
            assert q.total == total_js, caso

        assert abs(q.detraccion - detraccion_js) <= 1, caso
        # La detracción aparece en las mismas filas que en el simulador.
        assert (q.detraccion > 0) == (detraccion_js > 0), caso

    # Si esto cambia mucho, cambió una tasa y hay que revisar el archivo de valores.
    assert 0 < empates < len(VALORES["cotizaciones"]) // 10


def test_cotizaciones_con_centimos_en_el_neto():
    """Con céntimos en el neto, el orden del redondeo puede mover un céntimo."""
    for neto, nivel, modo, tarifa, fiscal, igv, total, detraccion in VALORES[
        "cotizaciones_con_centimos"
    ]:
        caso = f"neto={neto} nivel={nivel} modo={modo}"
        q = cotizar(neto, Nivel(nivel), Modo(modo))
        assert abs(q.tarifa - tarifa) <= 1, caso
        assert abs(q.fiscal - fiscal) <= 1, caso
        assert abs(q.igv - igv) <= 1, caso
        assert abs(q.total - total) <= 1, caso
        assert abs(q.detraccion - detraccion) <= 1, caso


def test_el_total_siempre_es_la_suma_de_sus_componentes():
    """Lo que el simulador no garantiza y el backend sí: el comprobante cuadra."""
    for neto, nivel, modo, *_ in VALORES["cotizaciones"] + VALORES["cotizaciones_con_centimos"]:
        q = cotizar(neto, Nivel(nivel), Modo(modo))
        assert q.total == q.neto + q.tarifa + q.fiscal + q.igv


def test_total_de_solicitud_con_ampliaciones():
    for caso in VALORES["totales_de_solicitud"]:
        resultado = total_solicitud(
            caso["neto"], caso["aprobadas"], Nivel(caso["nivel"]), Modo(caso["modo"])
        )
        q = resultado.cotizacion
        assert resultado.ampliaciones_neto == caso["ampliaciones_neto"], caso
        assert q.tarifa == caso["tarifa"], caso
        assert q.fiscal == caso["fiscal"], caso
        assert q.igv == caso["igv"], caso
        assert q.total == caso["total"], caso
        assert resultado.base.total == caso["base_total"], caso


def test_boletas_partidas():
    corregidas = 0
    for monto, partes_js in VALORES["boletas"]:
        partes = partir_boletas(monto)
        assert sum(partes) == monto, monto
        assert len(partes) == len(partes_js), monto
        if max(partes_js) > TOPE and monto > TOPE:
            # Caso que el simulador resuelve mal: una boleta le queda sobre el tope.
            corregidas += 1
            assert max(partes) <= TOPE, monto
        else:
            assert partes == partes_js, monto
    assert corregidas == 4  # S/ 2 099.99, 2 799.99, 3 499.99 y 4 199.99


def test_aporte_por_consumo():
    for monto, aporte in VALORES["aportes"]:
        assert aporte_consumo(monto) == aporte, monto


def test_cuota_del_nuevo_rus():
    for ventas, cuota in VALORES["cuotas_nrus"]:
        assert cuota_nrus(ventas) == cuota, ventas


@pytest.mark.parametrize(
    ("neto", "nivel", "tarifa", "igv", "total"),
    [
        # El ejemplo del documento técnico: servicio de S/ 105.93.
        (9_000, Nivel.PRO, 1_350, 243, 10_593),
        (10_000, Nivel.BASE, 2_000, 360, 12_360),
        (10_000, Nivel.ELITE, 1_000, 180, 11_180),
    ],
)
def test_ejemplos_del_documento(neto, nivel, tarifa, igv, total):
    q = cotizar(neto, nivel)
    assert (q.tarifa, q.igv, q.total) == (tarifa, igv, total)
