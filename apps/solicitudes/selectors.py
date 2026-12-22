"""Consultas de lectura de solicitudes. Cada una filtra por quién pregunta.

Una misma solicitud se ve distinto según el actor:
- el cliente dueño ve todo, incluido su código de llegada;
- un técnico la ve en su radar, sin dirección ni teléfono, mientras recibe ofertas;
- el técnico asignado la ve entre sus trabajos, ya con dirección y teléfono.
"""

from collections.abc import Iterable
from uuid import UUID

from django.db.models import QuerySet

from apps.comun.roles import Rol
from apps.ofertas import selectors as ofertas
from apps.precios import selectors as precios
from apps.tecnicos import selectors as tecnicos

from .dominio import fotos as reglas_de_fotos
from .dominio import zona
from .dominio.errores import FotoNoEncontrada, SolicitudNoEncontrada
from .dominio.estados import ESTADOS_ABIERTOS, Estado
from .models import Categoria, Solicitud, SolicitudEvento, SolicitudFoto, SolicitudVersion

_ABIERTOS = sorted(estado.value for estado in ESTADOS_ABIERTOS)


# ------------------------------------------------------------------ catálogo
def categorias() -> QuerySet[Categoria]:
    return Categoria.objects.all()


def categorias_por_slug(slugs: Iterable[str]) -> list[Categoria]:
    """Las categorías con esos slugs. Si falta alguna, la lista sale más corta."""
    return list(Categoria.objects.filter(slug__in=set(slugs)))


# ------------------------------------------------------------------ solicitudes
def _solicitudes() -> QuerySet[Solicitud]:
    """Solicitudes con lo que casi siempre se muestra junto, para no consultar fila por fila."""
    return (
        Solicitud.objects.select_related("categoria", "cliente", "tecnico__usuario")
        # `ampliaciones` es de la app ofertas: se lee por la relación, nunca se escribe.
        .prefetch_related("versiones", "fotos", "ampliaciones")
        .annotate(
            ofertas_en_subasta=ofertas.cuantas_en_subasta(),
            ampliaciones_neto=ofertas.neto_de_ampliaciones_aprobadas(),
        )
    )


def _una(consulta: QuerySet[Solicitud], solicitud_id: UUID | str) -> Solicitud:
    solicitud = consulta.filter(id=solicitud_id).first()
    if solicitud is None:
        raise SolicitudNoEncontrada("No existe esa solicitud.")
    return con_total([solicitud])[0]


def de_cliente(usuario, *, estado: str | None = None) -> list[Solicitud]:
    """Las solicitudes de ese cliente, de la más reciente a la más antigua."""
    consulta = _solicitudes().filter(cliente=usuario)
    if estado:
        consulta = consulta.filter(estado=Estado(estado).value)
    return con_total(consulta)


def solicitud_de_cliente(usuario, solicitud_id: UUID | str) -> Solicitud:
    return _una(_solicitudes().filter(cliente=usuario), solicitud_id)


def _radar_de(tecnico) -> QuerySet[Solicitud]:
    """Lo que un técnico puede cotizar: abiertas, de sus oficios y en su distrito."""
    distrito = zona.limpiar_distrito(tecnico.usuario.distrito)
    return _solicitudes().filter(
        estado__in=_ABIERTOS,
        precio_fijo=False,
        categoria__slug__in=tecnicos.oficios_de(tecnico),
        # Sin tildes ni mayúsculas: "Jesús María" y "jesus maria" son el mismo distrito.
        distrito__unaccent__iexact=distrito,
    )


def radar_de(tecnico) -> list[Solicitud]:
    return list(_radar_de(tecnico))


# Por qué un técnico no puede cotizar una solicitud. Es la misma regla del radar, dicha
# para una sola solicitud ya cargada: si cambia una, hay que cambiar la otra.
ES_A_PRECIO_FIJO = "precio_fijo"
ES_DE_OTRO_OFICIO = "otro_oficio"
ES_DE_OTRA_ZONA = "otra_zona"


def impedimento_para_cotizar(tecnico, solicitud: Solicitud) -> str | None:
    """Devuelve el motivo por el que ese técnico no puede ofertar, o None si puede."""
    if solicitud.precio_fijo:
        return ES_A_PRECIO_FIJO
    if solicitud.categoria.slug not in tecnicos.oficios_de(tecnico):
        return ES_DE_OTRO_OFICIO
    if not zona.misma_zona(solicitud.distrito, tecnico.usuario.distrito):
        return ES_DE_OTRA_ZONA
    return None


def solicitud_del_radar(tecnico, solicitud_id: UUID | str) -> Solicitud:
    return _una(_radar_de(tecnico), solicitud_id)


def trabajos_de(tecnico, *, estado: str | None = None) -> list[Solicitud]:
    """Las solicitudes que le asignaron a ese técnico, en curso o ya cerradas."""
    consulta = _solicitudes().filter(tecnico=tecnico)
    if estado:
        consulta = consulta.filter(estado=Estado(estado).value)
    return con_total(consulta)


def trabajo_de(tecnico, solicitud_id: UUID | str) -> Solicitud:
    return _una(_solicitudes().filter(tecnico=tecnico), solicitud_id)


def solicitud_por_id(solicitud_id: UUID | str) -> Solicitud:
    """Sin filtro de dueño. Para Operaciones y para servicios que ya validaron el permiso."""
    return _una(_solicitudes(), solicitud_id)


# ------------------------------------------------------------------ lo que cuelga de una solicitud
def version_actual(solicitud: Solicitud) -> SolicitudVersion:
    """La última versión: ahí está el detalle vigente del pedido."""
    # `versiones` viene ordenada de la más nueva a la más antigua.
    return solicitud.versiones.all()[0]


def aclaraciones(solicitud: Solicitud) -> list[str]:
    """Los mensajes que el cliente dejó para todos los técnicos, del primero al último."""
    return [v.aclaracion for v in reversed(solicitud.versiones.all()) if v.aclaracion]


def fotos_de(solicitud: Solicitud, *, momento: str | None = None) -> list[SolicitudFoto]:
    return [foto for foto in solicitud.fotos.all() if momento is None or foto.momento == momento]


def eventos_de(solicitud_id: UUID | str) -> QuerySet[SolicitudEvento]:
    return SolicitudEvento.objects.filter(solicitud_id=solicitud_id).select_related("actor")


def foto_visible_para(usuario, foto_id: UUID | str) -> SolicitudFoto:
    """Las fotos muestran la casa del cliente: cada actor ve solo las que le corresponden."""
    foto = SolicitudFoto.objects.select_related("solicitud__tecnico").filter(id=foto_id).first()
    if foto is None or not _puede_ver(usuario, foto):
        raise FotoNoEncontrada("No existe esa foto.")
    return foto


def _puede_ver(usuario, foto: SolicitudFoto) -> bool:
    solicitud = foto.solicitud
    if usuario.rol == Rol.OPS or solicitud.cliente_id == usuario.id:
        return True
    if usuario.rol != Rol.TECNICO:
        return False
    if solicitud.tecnico is not None and solicitud.tecnico.usuario_id == usuario.id:
        return reglas_de_fotos.visible_para_el_tecnico_asignado(solicitud.estado)
    # Un técnico que todavía puede cotizar ve las fotos del problema, y nada más.
    if not reglas_de_fotos.visible_en_el_radar(foto.momento, solicitud.estado):
        return False
    tecnico = tecnicos.tecnico_de(usuario)
    return _radar_de(tecnico).filter(id=solicitud.id).exists()


# ------------------------------------------------------------------ precio
def con_total(solicitudes: Iterable[Solicitud]) -> list[Solicitud]:
    """Le pone a cada solicitud su `total`: el precio final con las ampliaciones aprobadas.

    Antes de elegir una oferta no hay neto acordado, así que `total` queda en None. A cada
    ampliación le pone además `total_cliente`: lo que esa ampliación le suma al cliente.
    Cada versión de parámetros se lee una sola vez, aunque la lista tenga muchas solicitudes.
    """
    lista = list(solicitudes)
    parametros = {}
    for solicitud in lista:
        solicitud.total = None
        if solicitud.neto is None:
            continue
        version = solicitud.parametros_version
        if version not in parametros:
            parametros[version] = precios.parametros_de(version)
        reglas = {
            "nivel": solicitud.nivel_tecnico,
            "modo": solicitud.modo,
            "parametros": parametros[version],
        }
        ampliado = solicitud.ampliaciones_neto
        solicitud.total = precios.total_de_solicitud(
            solicitud.neto, [ampliado] if ampliado else [], **reglas
        )
        for ampliacion in solicitud.ampliaciones.all():
            ampliacion.total_cliente = precios.cotizar(ampliacion.neto, **reglas).total
    return lista
