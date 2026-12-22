"""Consultas de lectura de ofertas y ampliaciones.

Este archivo no importa nada de `solicitudes`: así `solicitudes` puede usarlo sin que
las dos apps se importen en círculo.
"""

from uuid import UUID

from django.db.models import Count, IntegerField, OuterRef, QuerySet, Subquery, Sum
from django.db.models.functions import Coalesce

from .dominio.errores import AmpliacionNoEncontrada, OfertaNoEncontrada
from .dominio.estados import ACTIVAS, EN_SUBASTA, EstadoAmpliacion, EstadoOferta
from .models import Ampliacion, Oferta

_EN_SUBASTA = sorted(estado.value for estado in EN_SUBASTA)
_ACTIVAS = sorted(estado.value for estado in ACTIVAS)

# Los valores posibles de cada estado, para quien describe estas tablas desde otra app.
ESTADOS_DE_OFERTA = [estado.value for estado in EstadoOferta]
ESTADOS_DE_AMPLIACION = [estado.value for estado in EstadoAmpliacion]


# ------------------------------------------------------------------ para anotar solicitudes
# Devuelven una expresión que se agrega a una consulta de solicitudes. Así una lista de
# muchas solicitudes trae estos números en la misma consulta, en vez de una por fila.
def cuantas_en_subasta() -> Coalesce:
    """Cuántas ofertas siguen en la subasta de cada solicitud."""
    conteo = (
        Oferta.objects.filter(solicitud=OuterRef("pk"), estado__in=_EN_SUBASTA)
        .values("solicitud")
        .annotate(total=Count("id"))
        .values("total")
    )
    return Coalesce(Subquery(conteo, output_field=IntegerField()), 0)


def neto_de_ampliaciones_aprobadas() -> Coalesce:
    """La suma de los netos de las ampliaciones que el cliente aprobó en cada solicitud."""
    suma = (
        Ampliacion.objects.filter(solicitud=OuterRef("pk"), estado=EstadoAmpliacion.APROBADA.value)
        .values("solicitud")
        .annotate(total=Sum("neto"))
        .values("total")
    )
    return Coalesce(Subquery(suma, output_field=IntegerField()), 0)


# ------------------------------------------------------------------ ofertas
def _ofertas() -> QuerySet[Oferta]:
    return Oferta.objects.select_related("tecnico__usuario")


def ofertas_de_solicitud(solicitud_id: UUID | str) -> QuerySet[Oferta]:
    """Lo que el cliente compara: las ofertas activas, de la más barata a la más cara."""
    return (
        _ofertas()
        .filter(solicitud_id=solicitud_id, estado__in=_ACTIVAS)
        .order_by("total_cliente", "creado_en")
    )


def oferta_por_id(oferta_id: UUID | str) -> Oferta:
    oferta = _ofertas().filter(id=oferta_id).first()
    if oferta is None:
        raise OfertaNoEncontrada("No existe esa oferta.")
    return oferta


def oferta_activa_de(tecnico, solicitud_id: UUID | str) -> Oferta | None:
    """La oferta con la que ese técnico participa en esa solicitud, si tiene una."""
    return (
        _ofertas().filter(solicitud_id=solicitud_id, tecnico=tecnico, estado__in=_ACTIVAS).first()
    )


def ofertas_activas_de(tecnico, solicitud_ids) -> dict[UUID, Oferta]:
    """Lo mismo para varias solicitudes a la vez: {id de la solicitud: oferta}."""
    ofertas = _ofertas().filter(
        solicitud_id__in=list(solicitud_ids), tecnico=tecnico, estado__in=_ACTIVAS
    )
    return {oferta.solicitud_id: oferta for oferta in ofertas}


def ofertas_enviadas_por(tecnico) -> QuerySet[Oferta]:
    """Las ofertas del técnico que siguen en una subasta, de la más reciente a la más antigua."""
    return _ofertas().filter(tecnico=tecnico, estado__in=_EN_SUBASTA).order_by("-creado_en")


def esta_elegida(oferta: Oferta) -> bool:
    return oferta.estado == EstadoOferta.ELEGIDA.value


# ------------------------------------------------------------------ ampliaciones
def ampliaciones_de(solicitud_id: UUID | str) -> QuerySet[Ampliacion]:
    return Ampliacion.objects.filter(solicitud_id=solicitud_id)


def ampliacion_por_id(ampliacion_id: UUID | str) -> Ampliacion:
    ampliacion = Ampliacion.objects.filter(id=ampliacion_id).first()
    if ampliacion is None:
        raise AmpliacionNoEncontrada("No existe esa ampliación.")
    return ampliacion


def ampliaciones_pendientes(solicitud_id: UUID | str) -> int:
    """Cuántas esperan respuesta del cliente. Con una pendiente el técnico no puede terminar."""
    return ampliaciones_de(solicitud_id).filter(estado=EstadoAmpliacion.PENDIENTE.value).count()


def netos_aprobados(solicitud_id: UUID | str) -> list[int]:
    """Los netos de las ampliaciones aprobadas: se suman al precio final."""
    aprobadas = ampliaciones_de(solicitud_id).filter(estado=EstadoAmpliacion.APROBADA.value)
    return list(aprobadas.values_list("neto", flat=True))
