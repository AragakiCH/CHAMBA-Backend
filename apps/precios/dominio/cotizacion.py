"""Motor de precios. Port de `quote`, `costoFiscal` y `totalRequest` de core.js.

El técnico ofrece su neto y el motor calcula cuánto ve el cliente.

B2C:  total = neto + tarifa + IGV de la tarifa
PSI:  total = (neto + tarifa + costo fiscal) + IGV de todo eso

Diferencia con el simulador: core.js arrastra decimales sin redondear y redondea solo al
mostrar. Aquí cada componente se redondea al céntimo y el total es la suma de los
componentes, para que el comprobante y el libro mayor cuadren siempre.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from apps.comun.dinero import aplicar_tasa, redondear
from apps.comun.modos import Modo

from .errores import NivelDesconocido
from .parametros import PARAMETROS_DEL_SIMULADOR, Nivel, Parametros
from .validacion import exigir_monto


@dataclass(frozen=True, slots=True)
class Cotizacion:
    """Desglose de un precio. Todos los montos en céntimos."""

    neto: int  # lo que recibe el técnico
    tarifa: int  # comisión de CHAMBA, sin IGV
    fiscal: int  # costo tributario de la boleta NRUS; solo en modo PSI
    igv: int
    total: int  # lo que paga el cliente
    markup: Decimal  # tasa de comisión aplicada
    detraccion: int  # parte del total que la empresa deposita en el Banco de la Nación

    @property
    def tarifa_con_igv(self) -> int:
        """Lo único que la billetera puede descontar: nunca el neto del técnico."""
        return self.tarifa + self.igv


@dataclass(frozen=True, slots=True)
class TotalSolicitud:
    """Precio de una solicitud con sus ampliaciones aprobadas."""

    cotizacion: Cotizacion  # neto original más ampliaciones
    base: Cotizacion  # solo el neto original
    ampliaciones_neto: int


def costo_fiscal(neto: int, parametros: Parametros = PARAMETROS_DEL_SIMULADOR) -> int:
    """Impuesto a la renta que PSI paga por no poder deducir la boleta del técnico.

    Se calcula con gross-up: neto x (1 - deducible) x renta / (1 - renta).
    """
    exigir_monto(neto)
    p = parametros
    return redondear(Decimal(neto) * (1 - p.deducible_nrus) * p.renta_psi / (1 - p.renta_psi))


def cotizar(
    neto: int,
    nivel: Nivel,
    modo: Modo = Modo.B2C,
    parametros: Parametros = PARAMETROS_DEL_SIMULADOR,
) -> Cotizacion:
    """Calcula el precio al cliente a partir del neto del técnico."""
    exigir_monto(neto)
    markup = _markup_de(nivel, parametros)
    tarifa = aplicar_tasa(neto, markup)

    if Modo(modo) is Modo.PSI:
        fiscal = costo_fiscal(neto, parametros)
        igv = aplicar_tasa(neto + tarifa + fiscal, parametros.igv)
        total = neto + tarifa + fiscal + igv
        detraccion = (
            aplicar_tasa(total, parametros.detraccion_tasa)
            if total >= parametros.detraccion_desde
            else 0
        )
        return Cotizacion(neto, tarifa, fiscal, igv, total, markup, detraccion)

    igv = aplicar_tasa(tarifa, parametros.igv)
    return Cotizacion(neto, tarifa, 0, igv, neto + tarifa + igv, markup, 0)


def total_solicitud(
    neto: int,
    ampliaciones_aprobadas: Iterable[int],
    nivel: Nivel,
    modo: Modo = Modo.B2C,
    parametros: Parametros = PARAMETROS_DEL_SIMULADOR,
) -> TotalSolicitud:
    """Precio final de una solicitud: neto original más los netos de las ampliaciones aprobadas.

    Quien llama filtra las ampliaciones: aquí solo llegan las que están en estado `aprobada`.
    """
    ampliaciones = list(ampliaciones_aprobadas)
    for monto in ampliaciones:
        exigir_monto(monto)
    ampliaciones_neto = sum(ampliaciones)
    return TotalSolicitud(
        cotizacion=cotizar(neto + ampliaciones_neto, nivel, modo, parametros),
        base=cotizar(neto, nivel, modo, parametros),
        ampliaciones_neto=ampliaciones_neto,
    )


def _markup_de(nivel: Nivel, parametros: Parametros) -> Decimal:
    try:
        return parametros.markup[Nivel(nivel)]
    except (ValueError, KeyError):
        raise NivelDesconocido(f"No hay comisión definida para el nivel {nivel!r}.") from None
