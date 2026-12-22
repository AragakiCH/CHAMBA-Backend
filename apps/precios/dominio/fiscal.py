"""Reglas fiscales del técnico en el Nuevo RUS. Port de `partirBoletas`, `aporteConsumo`
y `cuotaNrus` de core.js.

Todos los técnicos emiten boletas electrónicas del Nuevo RUS (RUC 10). No se admiten
recibos por honorarios.
"""

from apps.comun.dinero import aplicar_tasa

from .parametros import PARAMETROS_DEL_SIMULADOR, Parametros
from .validacion import exigir_monto


def partir_boletas(monto: int, parametros: Parametros = PARAMETROS_DEL_SIMULADOR) -> list[int]:
    """Divide una venta en boletas que no pasen del tope (S/ 700).

    Usa la menor cantidad de boletas posible, todas iguales, y deja los céntimos que
    sobran en la última: S/ 1 000.01 -> [500.00, 500.01].

    Corrige un caso de core.js: con S/ 2 099.99 el simulador devuelve
    [699.99, 699.99, 700.01] y la última boleta pasa el tope. Aquí, cuando eso ocurre,
    los céntimos sobrantes se reparten de uno en uno: [699.99, 700.00, 700.00].
    """
    exigir_monto(monto)
    tope = parametros.tope_boleta
    if not parametros.fraccionar_boletas or monto <= tope:
        return [monto]

    cantidad = -(-monto // tope)  # división con redondeo hacia arriba
    base, sobrante = divmod(monto, cantidad)
    partes = [base] * cantidad
    if base + sobrante <= tope:
        partes[-1] += sobrante
    else:
        for i in range(1, sobrante + 1):
            partes[-i] += 1
    return partes


def aporte_consumo(monto: int, parametros: Parametros = PARAMETROS_DEL_SIMULADOR) -> int:
    """Aporte del 1 % al fondo de pensiones del cliente (Ley 32123).

    Solo aplica a boletas de hasta el tope; una boleta mayor no genera aporte.
    """
    exigir_monto(monto)
    if monto > parametros.tope_boleta:
        return 0
    return aplicar_tasa(monto, parametros.aporte_consumo)


def cuota_nrus(
    ventas_del_mes: int, parametros: Parametros = PARAMETROS_DEL_SIMULADOR
) -> int | None:
    """Cuota mensual del Nuevo RUS según las ventas del mes.

    Devuelve None si las ventas pasan el tope del régimen (S/ 8 000): ese técnico ya no
    puede seguir en el Nuevo RUS y Operaciones debe revisarlo.
    """
    exigir_monto(ventas_del_mes)
    for limite, cuota in parametros.cuotas_nrus:
        if ventas_del_mes <= limite:
            return cuota
    return None
