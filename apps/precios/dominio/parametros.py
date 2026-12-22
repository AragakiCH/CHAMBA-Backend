"""Los números del negocio en un solo lugar.

Las funciones del dominio no llevan tasas ni topes escritos a mano: reciben un objeto
`Parametros`. Hoy sus valores por defecto son los de core.js del simulador. Desde la
etapa 3 saldrán de la tabla `parametros`, versionados y con vigencia, y cada solicitud
guardará con qué versión se cotizó para que un cambio de markup no altere lo ya cotizado.

Montos en céntimos (int) y tasas en Decimal.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType

from apps.comun.niveles import Nivel


class Modo(StrEnum):
    """Cómo se factura la solicitud."""

    B2C = "b2c"  # cliente final: boleta del técnico y boleta de CHAMBA por su tarifa
    PSI = "psi"  # empresa: el técnico emite boleta a PSI y PSI factura a la administradora


def _markup_del_simulador() -> Mapping[Nivel, Decimal]:
    return MappingProxyType(
        {
            Nivel.BASE: Decimal("0.20"),
            Nivel.PRO: Decimal("0.15"),
            Nivel.ELITE: Decimal("0.10"),
        }
    )


@dataclass(frozen=True, slots=True)
class Parametros:
    version: int = 1

    # --- tarifa de CHAMBA
    igv: Decimal = Decimal("0.18")
    markup: Mapping[Nivel, Decimal] = field(default_factory=_markup_del_simulador)

    # --- modo PSI
    # La boleta de un técnico del Nuevo RUS no es gasto deducible para PSI, así que el
    # precio absorbe el impuesto a la renta sobre ese costo.
    renta_psi: Decimal = Decimal("0.10")  # 0.10 MYPE Tributario; 0.295 régimen general
    deducible_nrus: Decimal = Decimal("0")  # parte del neto que PSI sí puede deducir
    detraccion_tasa: Decimal = Decimal("0.12")
    # El simulador la aplica desde S/ 700 inclusive. SUNAT la exige solo cuando el importe
    # supera S/ 700: para seguir esa regla el valor sería 70_001. Validar con el contador.
    detraccion_desde: int = 70_000

    # --- boletas del técnico (Nuevo RUS)
    tope_boleta: int = 70_000  # S/ 700: tope del aporte por consumo
    fraccionar_boletas: bool = True  # partir ventas mayores al tope en varias boletas
    aporte_consumo: Decimal = Decimal("0.01")
    # (ventas del mes hasta, cuota): S/ 5 000 -> S/ 20 y S/ 8 000 -> S/ 50
    cuotas_nrus: tuple[tuple[int, int], ...] = ((500_000, 2_000), (800_000, 5_000))


PARAMETROS_DEL_SIMULADOR = Parametros()
