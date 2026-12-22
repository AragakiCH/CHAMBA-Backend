"""Estados de una oferta y de una ampliación.

Una oferta nace `vigente`. Si el cliente actualiza su solicitud pasa a `desactualizada`
y no se puede elegir hasta que el técnico la confirme (`confirmada`) o envíe una nueva.
Cuando el cliente elige, la suya queda `elegida` y las demás `descartada`.

    vigente -> desactualizada -> confirmada -> elegida
                              \\-> descartada (la reemplazó otra, o el cliente eligió otra)
"""

from enum import StrEnum

from .errores import (
    AmpliacionYaRespondida,
    OfertaDesactualizada,
    OfertaNoVigente,
    OfertaYaEstaAlDia,
)


class EstadoOferta(StrEnum):
    VIGENTE = "vigente"
    DESACTUALIZADA = "desactualizada"
    CONFIRMADA = "confirmada"
    ELEGIDA = "elegida"
    DESCARTADA = "descartada"


# Las que el cliente puede elegir: hechas o confirmadas sobre la versión actual.
ELEGIBLES = frozenset({EstadoOferta.VIGENTE, EstadoOferta.CONFIRMADA})
# Las que siguen en la subasta. Cada técnico tiene a lo más una por solicitud.
EN_SUBASTA = ELEGIBLES | {EstadoOferta.DESACTUALIZADA}
# Las que ocupan el lugar del técnico en la solicitud: en subasta o ya elegida.
ACTIVAS = EN_SUBASTA | {EstadoOferta.ELEGIDA}


def exigir_en_subasta(estado: EstadoOferta | str) -> None:
    if EstadoOferta(estado) not in EN_SUBASTA:
        raise OfertaNoVigente(
            "Esa oferta ya no está en la subasta.", detalles={"estado": str(estado)}
        )


def exigir_elegible(
    estado: EstadoOferta | str, *, version_de_la_oferta: int, version_de_la_solicitud: int
) -> None:
    """Guarda de elegir: la oferta sigue en la subasta y es de la versión actual del pedido."""
    exigir_en_subasta(estado)
    al_dia = version_de_la_oferta == version_de_la_solicitud
    if EstadoOferta(estado) not in ELEGIBLES or not al_dia:
        raise OfertaDesactualizada(
            "La solicitud cambió después de esta oferta. "
            "El técnico debe confirmarla o ajustarla antes de que puedas elegirla."
        )


def al_confirmar(estado: EstadoOferta | str) -> EstadoOferta:
    """El técnico confirma su precio después de un cambio en la solicitud."""
    exigir_en_subasta(estado)
    if EstadoOferta(estado) is not EstadoOferta.DESACTUALIZADA:
        raise OfertaYaEstaAlDia("Tu oferta ya está al día: no hay nada que confirmar.")
    return EstadoOferta.CONFIRMADA


class EstadoAmpliacion(StrEnum):
    PENDIENTE = "pendiente"
    APROBADA = "aprobada"
    RECHAZADA = "rechazada"


def al_responder(estado: EstadoAmpliacion | str, *, aprobada: bool) -> EstadoAmpliacion:
    """El cliente aprueba o rechaza. Una ampliación se responde una sola vez."""
    if EstadoAmpliacion(estado) is not EstadoAmpliacion.PENDIENTE:
        raise AmpliacionYaRespondida(
            "Esa ampliación ya fue respondida.", detalles={"estado": str(estado)}
        )
    return EstadoAmpliacion.APROBADA if aprobada else EstadoAmpliacion.RECHAZADA
