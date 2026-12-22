"""Estados del técnico y lo que Operaciones puede hacer con cada uno.

    revision --aprobar--> activo --suspender--> suspendido --reactivar--> activo
    revision --rechazar--> rechazado

Tres strikes suspenden la cuenta.
"""

from enum import StrEnum

from .errores import EstadoNoPermite


class EstadoTecnico(StrEnum):
    REVISION = "revision"  # se registró y espera a Operaciones
    ACTIVO = "activo"
    SUSPENDIDO = "suspendido"
    RECHAZADO = "rechazado"


class AccionDeOps(StrEnum):
    APROBAR = "aprobar"
    RECHAZAR = "rechazar"
    SUSPENDER = "suspender"
    REACTIVAR = "reactivar"


TRANSICIONES: dict[tuple[EstadoTecnico, AccionDeOps], EstadoTecnico] = {
    (EstadoTecnico.REVISION, AccionDeOps.APROBAR): EstadoTecnico.ACTIVO,
    (EstadoTecnico.REVISION, AccionDeOps.RECHAZAR): EstadoTecnico.RECHAZADO,
    (EstadoTecnico.ACTIVO, AccionDeOps.SUSPENDER): EstadoTecnico.SUSPENDIDO,
    (EstadoTecnico.SUSPENDIDO, AccionDeOps.REACTIVAR): EstadoTecnico.ACTIVO,
}

MAX_STRIKES = 3


def siguiente(estado: EstadoTecnico, accion: AccionDeOps) -> EstadoTecnico:
    """El estado al que lleva la acción, o EstadoNoPermite si no aplica."""
    destino = TRANSICIONES.get((EstadoTecnico(estado), AccionDeOps(accion)))
    if destino is None:
        raise EstadoNoPermite(
            f"Un técnico en estado '{estado}' no se puede {accion}.",
            detalles={"estado": str(estado), "accion": str(accion)},
        )
    return destino


def suspende_por_strikes(total_de_strikes: int) -> bool:
    """Al tercer strike la cuenta queda suspendida."""
    return total_de_strikes >= MAX_STRIKES


def puede_conectarse(estado: EstadoTecnico) -> bool:
    """Solo un técnico activo aparece en línea y ve el radar."""
    return estado == EstadoTecnico.ACTIVO
