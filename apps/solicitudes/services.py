"""Casos de uso de una solicitud: pedir, actualizar, trabajar, cerrar y cancelar.

Cada función es un caso de uso. Las que cambian el estado siguen siempre el mismo orden:

1. abren una transacción y bloquean la fila de la solicitud, para que dos acciones a la
   vez no se pisen;
2. comprueban que quien pide la acción es parte de la solicitud;
3. le preguntan a la máquina de estados (dominio/estados.py) si la acción existe en ese
   estado y para ese rol, y validan las guardas de dominio/reglas.py;
4. guardan el estado nuevo y dejan el evento en `solicitud_eventos`.

La subasta (ofertar, elegir) y las ampliaciones son de la app `ofertas`, que usa las tres
funciones del final de este archivo para mover el estado de la solicitud.
"""

from collections.abc import Sequence
from uuid import UUID

from django.conf import settings
from django.db import transaction

from apps.comun import archivos, auditoria
from apps.comun.contacto import exigir_sin_contacto
from apps.comun.roles import Rol
from apps.cuentas import selectors as cuentas
from apps.ofertas import selectors as consultas_de_ofertas
from apps.ofertas import services as ofertas
from apps.precios import selectors as precios

from . import selectors
from .dominio import fotos as reglas_de_fotos
from .dominio import reglas, zona
from .dominio.errores import (
    CategoriaDesconocida,
    CodigoBloqueado,
    CodigoIncorrecto,
    DistritoRequerido,
    PagoRequerido,
    PerfilIncompleto,
    SinCambios,
    SolicitudNoEncontrada,
)
from .dominio.estados import Accion, Estado, siguiente
from .dominio.fotos import Momento
from .models import Solicitud, SolicitudEvento, SolicitudFoto, SolicitudVersion


# ====================================================================== el cliente pide
def crear(
    cliente,
    *,
    categoria: str,
    detalle: str,
    direccion_id: UUID | str,
    ventana: str | None = None,
    distrito: str | None = None,
    consent_fotos: bool = False,
    fotos: Sequence = (),
) -> Solicitud:
    """Publica una solicitud. Desde ese momento los técnicos de la zona pueden ofertar."""
    if not cuentas.tiene_perfil_completo(cliente):
        raise PerfilIncompleto(
            "Completa tu nombre y tu DNI antes de pedir un servicio: van en tus boletas."
        )
    encontradas = selectors.categorias_por_slug([categoria])
    if not encontradas:
        raise CategoriaDesconocida("Ese oficio no existe.", detalles={"categoria": categoria})
    detalle = reglas.exigir_detalle(detalle)
    ventana = reglas.limpiar_ventana(ventana)
    lugar = cuentas.direccion_de(cliente, direccion_id)
    distrito = zona.limpiar_distrito(distrito) or zona.limpiar_distrito(cliente.distrito)
    if not distrito:
        raise DistritoRequerido("Indica en qué distrito es el servicio.")
    extensiones = _validar_fotos(fotos)

    with transaction.atomic():
        solicitud = Solicitud.objects.create(
            cliente=cliente,
            categoria=encontradas[0],
            ventana=ventana,
            direccion=lugar.direccion,
            distrito=distrito,
            ubicacion=lugar.ubicacion,
            consent_fotos=consent_fotos,
            # Todo lo que se cotice en esta solicitud usará esta versión de parámetros.
            parametros_version=precios.version_vigente(),
        )
        SolicitudVersion.objects.create(
            solicitud=solicitud, version=solicitud.version, detalle=detalle, ventana=ventana
        )
        _guardar_fotos(solicitud, Momento.PROBLEMA, fotos, extensiones)
        SolicitudEvento.objects.create(
            solicitud=solicitud, a_estado=solicitud.estado, actor=cliente
        )
    return selectors.solicitud_de_cliente(cliente, solicitud.id)


def actualizar(
    solicitud_id: UUID | str,
    *,
    por,
    detalle: str | None = None,
    ventana: str | None = None,
    aclaracion: str | None = None,
    fotos: Sequence = (),
) -> Solicitud:
    """El cliente corrige o completa su pedido sin cancelarlo.

    No es un cambio de estado: sube la versión y las ofertas que ya tenía quedan
    `desactualizada` hasta que cada técnico confirme su precio o envíe uno nuevo.
    """
    extensiones = _validar_fotos(fotos)
    aclaracion = exigir_sin_contacto(aclaracion)

    with transaction.atomic():
        solicitud = bloquear(solicitud_id)
        _exigir_dueno(solicitud, por)
        reglas.exigir_editable(solicitud.estado)

        actual = solicitud.versiones.order_by("-version").first()
        nuevo_detalle = actual.detalle if detalle is None else reglas.exigir_detalle(detalle)
        nueva_ventana = solicitud.ventana if ventana is None else reglas.limpiar_ventana(ventana)
        cambio_algo = (
            nuevo_detalle != actual.detalle
            or nueva_ventana != solicitud.ventana
            or bool(aclaracion)
            or bool(fotos)
        )
        if not cambio_algo:
            raise SinCambios("No cambiaste nada en la solicitud.")

        solicitud.version = reglas.siguiente_version(solicitud.version)
        solicitud.ventana = nueva_ventana
        solicitud.save(update_fields=["version", "ventana", "actualizado_en"])
        SolicitudVersion.objects.create(
            solicitud=solicitud,
            version=solicitud.version,
            detalle=nuevo_detalle,
            ventana=nueva_ventana,
            aclaracion=aclaracion,
        )
        _guardar_fotos(solicitud, Momento.PROBLEMA, fotos, extensiones)
        ofertas.desactualizar(solicitud.id)
    return selectors.solicitud_de_cliente(por, solicitud.id)


def cancelar(solicitud_id: UUID | str, *, por, motivo: str = "") -> Solicitud:
    """Cancela una solicitud que todavía no termina. Pueden el cliente, su técnico u Operaciones.

    Cancelar después del match tiene costo: queda anotado en el evento (`tras_match`), que
    es de donde salen las métricas de fuga del cliente y de cumplimiento del técnico.
    """
    with transaction.atomic():
        solicitud = bloquear(solicitud_id)
        _exigir_participante(solicitud, por)
        tras_match = reglas.es_cancelacion_tras_match(Estado(solicitud.estado))
        _transicionar(
            solicitud,
            Accion.CANCELAR,
            actor=por,
            metadata={"motivo": motivo.strip(), "tras_match": tras_match, "cancelo": por.rol},
        )
        ofertas.descartar(solicitud.id)
    if por.rol == Rol.OPS:
        auditoria.registrar("solicitud.cancelar", por=por, objeto=solicitud, motivo=motivo.strip())
    return selectors.solicitud_por_id(solicitud.id)


# ====================================================================== el técnico trabaja
def salir(solicitud_id: UUID | str, *, por) -> Solicitud:
    """El técnico avisa que va en camino."""
    with transaction.atomic():
        solicitud = bloquear(solicitud_id)
        _exigir_asignado(solicitud, por)
        _transicionar(solicitud, Accion.SALIR, actor=por)
    return selectors.solicitud_por_id(solicitud.id)


def llegar(solicitud_id: UUID | str, *, por, latitud: float, longitud: float) -> Solicitud:
    """El técnico marca que llegó. Solo vale si su GPS está cerca del domicilio.

    El punto donde lo marcó queda en el evento: es la única posición que se guarda.
    """
    with transaction.atomic():
        solicitud = bloquear(solicitud_id)
        _exigir_asignado(solicitud, por)
        siguiente(Estado(solicitud.estado), Accion.LLEGAR, por.rol)
        domicilio = solicitud.ubicacion
        reglas.exigir_llegada_al_domicilio(
            lat_tecnico=latitud,
            lon_tecnico=longitud,
            lat_domicilio=domicilio.y,
            lon_domicilio=domicilio.x,
        )
        distancia = reglas.distancia_en_metros(latitud, longitud, domicilio.y, domicilio.x)
        _transicionar(
            solicitud,
            Accion.LLEGAR,
            actor=por,
            metadata={"latitud": latitud, "longitud": longitud, "distancia_m": round(distancia)},
        )
    return selectors.solicitud_por_id(solicitud.id)


def iniciar(solicitud_id: UUID | str, *, por, codigo: str) -> Solicitud:
    """El técnico escribe el código que el cliente le dicta en la puerta y empieza a trabajar.

    Un código errado suma un intento fallido. Ese conteo se guarda aunque la acción falle:
    por eso el error se lanza después de cerrar la transacción, no dentro.
    """
    with transaction.atomic():
        solicitud = bloquear(solicitud_id)
        _exigir_asignado(solicitud, por)
        siguiente(Estado(solicitud.estado), Accion.INICIAR, por.rol)
        if reglas.codigo_bloqueado(solicitud.codigo_intentos):
            raise CodigoBloqueado(
                "Se agotaron los intentos del código de llegada. Escríbenos para ayudarte."
            )
        acerto = reglas.codigo_coincide(solicitud.codigo, codigo)
        if acerto:
            _transicionar(solicitud, Accion.INICIAR, actor=por)
        else:
            solicitud.codigo_intentos += 1
            solicitud.save(update_fields=["codigo_intentos", "actualizado_en"])

    if not acerto:
        restantes = reglas.MAX_INTENTOS_DEL_CODIGO - solicitud.codigo_intentos
        raise CodigoIncorrecto(
            "Ese no es el código. Pídeselo de nuevo al cliente.",
            detalles={"intentos_restantes": restantes},
        )
    return selectors.solicitud_por_id(solicitud.id)


def agregar_foto(solicitud_id: UUID | str, *, por, momento: str, archivo) -> SolicitudFoto:
    """El técnico sube la foto del antes o la del después."""
    extension = archivos.validar_subida(archivo, reglas_de_fotos.FORMATOS)
    with transaction.atomic():
        solicitud = bloquear(solicitud_id)
        _exigir_asignado(solicitud, por)
        reglas_de_fotos.exigir_momento_permitido(momento, rol=por.rol, estado=solicitud.estado)
        (foto,) = _guardar_fotos(solicitud, Momento(momento), [archivo], [extension])
    return foto


def terminar(solicitud_id: UUID | str, *, por) -> Solicitud:
    """El técnico cierra el trabajo.

    Exige la foto del después y que no quede una ampliación sin responder.
    """
    with transaction.atomic():
        solicitud = bloquear(solicitud_id)
        _exigir_asignado(solicitud, por)
        siguiente(Estado(solicitud.estado), Accion.TERMINAR, por.rol)
        reglas.exigir_cierre_completo(
            fotos_de_cierre=solicitud.fotos.filter(momento=Momento.DESPUES.value).count(),
            ampliaciones_pendientes=consultas_de_ofertas.ampliaciones_pendientes(solicitud.id),
        )
        _transicionar(solicitud, Accion.TERMINAR, actor=por)
    return selectors.solicitud_por_id(solicitud.id)


# ====================================================================== el cierre
def confirmar(solicitud_id: UUID | str, *, por, metadata: dict | None = None) -> Solicitud:
    """El cliente da su conformidad y el servicio queda `confirmado`.

    En B2C la conformidad llega junto con el pago. Esta función solo cambia el estado:
    quien cobra (la app `pagos`, desde la etapa 5) la llama dentro de su transacción.
    """
    with transaction.atomic():
        solicitud = bloquear(solicitud_id)
        _exigir_dueno(solicitud, por)
        _transicionar(solicitud, Accion.CONFIRMAR, actor=por, metadata=metadata)
    return selectors.solicitud_por_id(solicitud.id)


def confirmar_con_pago_simulado(solicitud_id: UUID | str, *, por) -> Solicitud:
    """Confirma sin cobrar. Existe solo para probar el recorrido completo en desarrollo.

    Se apaga con PAGOS_SIMULADOS (config/settings). En producción responde `pago_requerido`
    hasta que la etapa 5 traiga el cobro real con Culqi, que reemplaza a esta función.
    """
    if not settings.PAGOS_SIMULADOS:
        raise PagoRequerido("El servicio se confirma al pagarlo, y el pago en la app aún no está.")
    return confirmar(solicitud_id, por=por, metadata={"pago": "simulado"})


# ====================================================================== para la app `ofertas`
def bloquear(solicitud_id: UUID | str) -> Solicitud:
    """Trae la solicitud bloqueando su fila. Hay que llamarla dentro de una transacción.

    Mientras dure la transacción nadie más puede cambiarla: así no se eligen dos ofertas
    ni se aplican dos acciones del técnico a la vez.
    """
    solicitud = (
        Solicitud.objects.select_for_update(of=("self",))
        .select_related("tecnico", "categoria")
        .filter(id=solicitud_id)
        .first()
    )
    if solicitud is None:
        raise SolicitudNoEncontrada("No existe esa solicitud.")
    return solicitud


def recibir_oferta(solicitud: Solicitud, *, actor) -> None:
    """Comprueba que la solicitud admite ofertas. Con la primera pasa a `con_ofertas`."""
    destino = siguiente(Estado(solicitud.estado), Accion.OFERTAR, actor.rol)
    if destino.value != solicitud.estado:
        _transicionar(solicitud, Accion.OFERTAR, actor=actor)


def asignar(solicitud: Solicitud, *, tecnico, neto: int, nivel: str, actor, oferta_id) -> None:
    """El cliente eligió una oferta: la solicitud queda `asignada` a ese técnico.

    Aquí nace el código de llegada, y desde aquí el técnico ve la dirección y el teléfono.
    """
    solicitud.tecnico = tecnico
    solicitud.neto = neto
    solicitud.nivel_tecnico = str(nivel)
    solicitud.codigo = reglas.generar_codigo_de_llegada()
    solicitud.codigo_intentos = 0
    _transicionar(
        solicitud,
        Accion.ELEGIR,
        actor=actor,
        metadata={"oferta": str(oferta_id), "neto": neto},
        campos=("tecnico", "neto", "nivel_tecnico", "codigo", "codigo_intentos"),
    )


def registrar_ampliacion(solicitud: Solicitud, *, actor, ampliacion_id, neto: int) -> None:
    """El técnico pidió ampliar el presupuesto. El estado sigue en `en_trabajo`."""
    _transicionar(
        solicitud,
        Accion.AMPLIAR,
        actor=actor,
        metadata={"ampliacion": str(ampliacion_id), "neto": neto},
    )


def exigir_dueno(solicitud: Solicitud, usuario) -> None:
    """Para `ofertas`: quien elige una oferta o responde una ampliación es el dueño."""
    _exigir_dueno(solicitud, usuario)


def exigir_asignado(solicitud: Solicitud, usuario) -> None:
    """Para `ofertas`: quien pide una ampliación es el técnico asignado."""
    _exigir_asignado(solicitud, usuario)


# ====================================================================== ayudas
def _transicionar(
    solicitud: Solicitud,
    accion: Accion,
    *,
    actor,
    metadata: dict | None = None,
    campos: Sequence[str] = (),
) -> None:
    """Aplica la acción según la máquina de estados y deja el evento.

    `actor` es el usuario que la pide. `campos` son las otras columnas que cambiaron
    junto con el estado y que hay que guardar en la misma escritura.
    """
    anterior = solicitud.estado
    solicitud.estado = siguiente(Estado(anterior), accion, actor.rol).value
    solicitud.save(update_fields=["estado", "actualizado_en", *campos])
    SolicitudEvento.objects.create(
        solicitud=solicitud,
        de_estado=anterior,
        a_estado=solicitud.estado,
        actor=actor,
        metadata=metadata or {},
    )


def _exigir_dueno(solicitud: Solicitud, usuario) -> None:
    # Para quien no es parte, la solicitud no existe: no se revela que hay una con ese id.
    if solicitud.cliente_id != usuario.id:
        raise SolicitudNoEncontrada("No existe esa solicitud.")


def _exigir_asignado(solicitud: Solicitud, usuario) -> None:
    if solicitud.tecnico is None or solicitud.tecnico.usuario_id != usuario.id:
        raise SolicitudNoEncontrada("No existe esa solicitud.")


def _exigir_participante(solicitud: Solicitud, usuario) -> None:
    """Parte de la solicitud: su cliente, su técnico asignado u Operaciones."""
    if usuario.rol == Rol.OPS:
        return
    es_el_tecnico = solicitud.tecnico is not None and solicitud.tecnico.usuario_id == usuario.id
    if solicitud.cliente_id != usuario.id and not es_el_tecnico:
        raise SolicitudNoEncontrada("No existe esa solicitud.")


def _validar_fotos(fotos: Sequence) -> list[str]:
    """Revisa cada archivo antes de abrir la transacción. Devuelve sus extensiones."""
    reglas_de_fotos.exigir_cantidad(len(fotos))
    return [archivos.validar_subida(foto, reglas_de_fotos.FORMATOS) for foto in fotos]


def _guardar_fotos(
    solicitud: Solicitud, momento: Momento, fotos: Sequence, extensiones: Sequence[str]
) -> list[SolicitudFoto]:
    guardadas = []
    for archivo, extension in zip(fotos, extensiones, strict=True):
        archivo.name = f"{momento.value}.{extension}"
        guardadas.append(
            SolicitudFoto.objects.create(
                solicitud=solicitud, momento=momento.value, archivo=archivo
            )
        )
    return guardadas
