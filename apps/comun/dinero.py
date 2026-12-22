"""Dinero en céntimos enteros. Todo redondeo del backend pasa por este archivo.

Reglas:

- Un monto es un `int` de céntimos: S/ 105.93 es 10593. Así se guarda y así se suma.
- Las tasas (IGV, markup) son `Decimal` creados desde texto: Decimal("0.18").
- Nunca `float`: 14.25 * 0.18 da 2.5649999999999995 en binario y pierde un céntimo.
- El redondeo es "mitad hacia arriba" (ROUND_HALF_UP), que para montos positivos es lo
  que hace Math.round en el simulador. El round() de Python redondea al par y no sirve.
"""

from decimal import ROUND_HALF_UP, Decimal

CENTIMOS_POR_SOL = 100


def redondear(valor: Decimal) -> int:
    """Redondea una cantidad de céntimos al entero más cercano, mitad hacia arriba."""
    if not isinstance(valor, Decimal):
        raise TypeError(f"Se esperaba Decimal y llegó {type(valor).__name__}")
    return int(valor.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def a_centimos(soles: Decimal | int | str) -> int:
    """Convierte soles a céntimos: "105.93" -> 10593. No acepta float."""
    if isinstance(soles, bool) or not isinstance(soles, (Decimal, int, str)):
        raise TypeError(f"Los soles van como Decimal, int o texto; llegó {type(soles).__name__}")
    return redondear(Decimal(soles) * CENTIMOS_POR_SOL)


def a_soles(centimos: int) -> Decimal:
    """Convierte céntimos a soles con dos decimales: 10593 -> Decimal("105.93")."""
    _exigir_centimos(centimos)
    return (Decimal(centimos) / CENTIMOS_POR_SOL).quantize(Decimal("0.01"))


def aplicar_tasa(centimos: int, tasa: Decimal) -> int:
    """Aplica una tasa a un monto y redondea: aplicar_tasa(1350, Decimal("0.18")) -> 243."""
    _exigir_centimos(centimos)
    if not isinstance(tasa, Decimal):
        raise TypeError(f"La tasa va como Decimal; llegó {type(tasa).__name__}")
    return redondear(Decimal(centimos) * tasa)


def formatear(centimos: int) -> str:
    """Texto para registros y mensajes: 112000 -> "S/ 1,120.00"."""
    return f"S/ {a_soles(centimos):,.2f}"


def _exigir_centimos(centimos: int) -> None:
    if isinstance(centimos, bool) or not isinstance(centimos, int):
        raise TypeError(f"Los céntimos van como int; llegó {type(centimos).__name__}")
