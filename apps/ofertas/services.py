"""Casos de uso de la subasta y de las ampliaciones.

El estado de la solicitud no se toca desde aquí: se le pide a `solicitudes.services`,
que es quien conoce la máquina de estados. Esta app guarda y valida ofertas y ampliaciones.

`solicitudes` y `ofertas` se llaman entre sí por sus servicios: al elegir una oferta se
asigna la solicitud, y al actualizar una solicitud se desactualizan sus ofertas.
"""

from uuid import UUID

from django.db import transaction

from apps.comun.contacto import exigir_sin_contacto
from apps.precios import selectors as precios
from apps.solicitudes import selectors as consultas_de_solicitudes
from apps.solicitudes import services as solicitudes
from apps.tecnicos import selectors as tecnicos

from . import selectors
from .dominio import reglas
from .dominio.errores import (
    FueraDeTuZona,
    OfertaNoEncontrada,
    OficioNoHabilitado,
    SolicitudAPrecioFijo,
    TecnicoNoDisponible,
    YaHayUnaAmpliacionPendiente,
)
from .dominio.estados import (
    EN_SUBASTA,
    EstadoAmpliacion,
    EstadoOferta,
    al_confirmar,
    al_responder,
    exigir_elegible,
)
from .models import Ampliacion, Oferta

_EN_SUBASTA = sorted(estado.value for estado in EN_SUBASTA)


# ====================================================================== el técnico oferta
def ofertar(
    solicitud_id: UUID | str, *, por, neto: int, llegada_min: int, mensaje: str = ""
) -> Oferta:
    """El técnico ofrece su neto. El total que verá el cliente se calcula aquí y se congela.

    Si ya tenía una oferta en esa solicitud, la nueva la reemplaza.
    """
    reglas.exigir_neto(neto)
    reglas.exigir_llegada(llegada_min)
    mensaje = exigir_sin_contacto(mensaje)[: reglas.LARGO_DEL_MENSAJE]
    tecnico = tecnicos.tecnico_activo_de(por)

    with transaction.atomic():
        solicitud = solicitudes.bloquear(solicitud_id)
        _exigir_que_pueda_cotizar(tecnico, solicitud)
        solicitudes.recibir_oferta(solicitud, actor=por)

        cotizacion = precios.cotizar(
            neto,
            nivel=tecnico.nivel,
            modo=solicitud.modo,
            parametros=precios.parametros_de(solicitud.parametros_version),
        )
        # La anterior deja su lugar: un técnico tiene una sola oferta activa por solicitud.
        Oferta.objects.filter(solicitud=solicitud, tecnico=tecnico, estado__in=_EN_SUBASTA).update(
            estado=EstadoOferta.DESCARTADA.value
        )
        oferta = Oferta.objects.create(
            solicitud=solicitud,
            tecnico=tecnico,
            version_solicitud=solicitud.version,
            neto=neto,
            total_cliente=cotizacion.total,
            nivel=tecnico.nivel,
            llegada_min=llegada_min,
            mensaje=mensaje,
        )
    return selectors.oferta_por_id(oferta.id)


def confirmar(oferta_id: UUID | str, *, por) -> Oferta:
    """El técnico revisó el cambio en la solicitud y mantiene su precio."""
    tecnico = tecnicos.tecnico_activo_de(por)
    with transaction.atomic():
        oferta = _oferta_de(tecnico, oferta_id)
        solicitud = solicitudes.bloquear(oferta.solicitud_id)
        oferta.refresh_from_db()
        oferta.estado = al_confirmar(oferta.estado).value
        oferta.version_solicitud = solicitud.version
        oferta.save(update_fields=["estado", "version_solicitud", "actualizado_en"])
    return selectors.oferta_por_id(oferta.id)


# ====================================================================== el cliente elige
def elegir(oferta_id: UUID | str, *, por) -> Oferta:
    """El cliente elige una oferta: la solicitud queda asignada a ese técnico.

    La suya pasa a `elegida` y las demás a `descartada`. Con la fila de la solicitud
    bloqueada no se pueden elegir dos ofertas a la vez.
    """
    with transaction.atomic():
        oferta = selectors.oferta_por_id(oferta_id)
        solicitud = solicitudes.bloquear(oferta.solicitud_id)
        solicitudes.exigir_dueno(solicitud, por)
        oferta.refresh_from_db()

        exigir_elegible(
            oferta.estado,
            version_de_la_oferta=oferta.version_solicitud,
            version_de_la_solicitud=solicitud.version,
        )
        tecnico = oferta.tecnico
        if not tecnicos.esta_activo(tecnico):
            raise TecnicoNoDisponible("Ese técnico ya no está disponible. Elige otra oferta.")

        solicitudes.asignar(
            solicitud,
            tecnico=tecnico,
            neto=oferta.neto,
            nivel=oferta.nivel,
            actor=por,
            oferta_id=oferta.id,
        )
        Oferta.objects.filter(solicitud=solicitud, estado__in=_EN_SUBASTA).exclude(
            id=oferta.id
        ).update(estado=EstadoOferta.DESCARTADA.value)
        oferta.estado = EstadoOferta.ELEGIDA.value
        oferta.save(update_fields=["estado", "actualizado_en"])
    return selectors.oferta_por_id(oferta.id)


# ====================================================================== ampliaciones
def pedir_ampliacion(solicitud_id: UUID | str, *, por, concepto: str, neto: int) -> Ampliacion:
    """El técnico encontró algo más y pide ampliar el presupuesto. No sigue hasta la respuesta."""
    concepto = reglas.exigir_concepto(concepto)
    reglas.exigir_neto(neto)
    with transaction.atomic():
        solicitud = solicitudes.bloquear(solicitud_id)
        solicitudes.exigir_asignado(solicitud, por)
        if selectors.ampliaciones_pendientes(solicitud.id):
            raise YaHayUnaAmpliacionPendiente(
                "Ya hay una ampliación esperando respuesta del cliente."
            )
        ampliacion = Ampliacion(solicitud=solicitud, concepto=concepto, neto=neto)
        solicitudes.registrar_ampliacion(
            solicitud, actor=por, ampliacion_id=ampliacion.id, neto=neto
        )
        ampliacion.save()
    return ampliacion


def responder_ampliacion(ampliacion_id: UUID | str, *, por, aprobada: bool) -> Ampliacion:
    """El cliente aprueba o rechaza la ampliación. Si la aprueba, su neto se suma al total."""
    with transaction.atomic():
        ampliacion = selectors.ampliacion_por_id(ampliacion_id)
        solicitud = solicitudes.bloquear(ampliacion.solicitud_id)
        solicitudes.exigir_dueno(solicitud, por)
        ampliacion.refresh_from_db()
        ampliacion.estado = al_responder(ampliacion.estado, aprobada=aprobada).value
        ampliacion.save(update_fields=["estado", "actualizado_en"])
    return ampliacion


# ====================================================================== para la app `solicitudes`
def desactualizar(solicitud_id: UUID | str) -> int:
    """El cliente actualizó su solicitud: las ofertas que tenía quedan por confirmar."""
    return Oferta.objects.filter(
        solicitud_id=solicitud_id,
        estado__in=[EstadoOferta.VIGENTE.value, EstadoOferta.CONFIRMADA.value],
    ).update(estado=EstadoOferta.DESACTUALIZADA.value)


def descartar(solicitud_id: UUID | str) -> int:
    """La solicitud se cerró sin elegir: sus ofertas salen de la subasta.

    También cierra una ampliación que hubiera quedado sin responder.
    """
    Ampliacion.objects.filter(
        solicitud_id=solicitud_id, estado=EstadoAmpliacion.PENDIENTE.value
    ).update(estado=EstadoAmpliacion.RECHAZADA.value)
    return Oferta.objects.filter(solicitud_id=solicitud_id, estado__in=_EN_SUBASTA).update(
        estado=EstadoOferta.DESCARTADA.value
    )


# ====================================================================== ayudas
def _exigir_que_pueda_cotizar(tecnico, solicitud) -> None:
    """Guarda de ofertar: el técnico ejerce ese oficio y la solicitud es de su distrito."""
    impedimento = consultas_de_solicitudes.impedimento_para_cotizar(tecnico, solicitud)
    if impedimento == consultas_de_solicitudes.ES_A_PRECIO_FIJO:
        raise SolicitudAPrecioFijo("Esta solicitud es a precio fijo: no recibe ofertas.")
    if impedimento == consultas_de_solicitudes.ES_DE_OTRO_OFICIO:
        raise OficioNoHabilitado(
            f"No tienes registrado el oficio de {solicitud.categoria.nombre}.",
            detalles={"categoria": solicitud.categoria.slug},
        )
    if impedimento == consultas_de_solicitudes.ES_DE_OTRA_ZONA:
        raise FueraDeTuZona(
            "Esta solicitud es de otro distrito.", detalles={"distrito": solicitud.distrito}
        )


def _oferta_de(tecnico, oferta_id: UUID | str) -> Oferta:
    """Una oferta de ese técnico. Las de otros no existen para él."""
    oferta = selectors.oferta_por_id(oferta_id)
    if oferta.tecnico_id != tecnico.id:
        raise OfertaNoEncontrada("No existe esa oferta.")
    return oferta
