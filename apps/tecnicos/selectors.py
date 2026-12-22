"""Consultas de lectura de técnicos."""

from uuid import UUID

from django.db.models import Prefetch, QuerySet

from apps.comun.niveles import Nivel
from apps.comun.roles import Rol
from apps.cuentas import selectors as cuentas

from .dominio import requisitos
from .dominio.errores import DocumentoNoEncontrado, TecnicoNoActivo, TecnicoNoEncontrado
from .dominio.estados import EstadoTecnico
from .models import PortafolioFoto, Tecnico, TecnicoDocumento, TecnicoOficio


def _con_todo() -> QuerySet[Tecnico]:
    """Técnicos con lo que casi siempre se muestra junto, para no consultar fila por fila."""
    oficios = Prefetch("oficios_elegidos", TecnicoOficio.objects.select_related("categoria"))
    return (
        Tecnico.objects.select_related("usuario")
        .annotate(mandato_sunat=cuentas.con_mandato_sunat("usuario_id"))
        .prefetch_related(oficios, "documentos", "strikes", "fotos")
    )


def tecnico_de(usuario) -> Tecnico:
    """El perfil de técnico de ese usuario."""
    tecnico = _con_todo().filter(usuario=usuario).first()
    if tecnico is None:
        raise TecnicoNoEncontrado("Esta cuenta no está registrada como técnico.")
    return tecnico


def nivel_de(usuario) -> Nivel:
    return Nivel(tecnico_de(usuario).nivel)


def tecnico_activo_de(usuario) -> Tecnico:
    """El técnico de ese usuario, solo si Operaciones lo tiene activo.

    Es lo que piden las acciones que solo un técnico aprobado puede hacer, como ofertar.
    """
    tecnico = tecnico_de(usuario)
    if not esta_activo(tecnico):
        raise TecnicoNoActivo(
            "Tu cuenta de técnico no está activa.", detalles={"estado": tecnico.estado}
        )
    return tecnico


def esta_activo(tecnico: Tecnico) -> bool:
    return tecnico.estado == EstadoTecnico.ACTIVO.value


def oficios_de(tecnico: Tecnico) -> list[str]:
    """Los slugs de los oficios que ejerce, con el principal primero."""
    return [elegido.categoria.slug for elegido in tecnico.oficios_elegidos.all()]


def tecnico_por_id(tecnico_id: UUID | str) -> Tecnico:
    tecnico = _con_todo().filter(id=tecnico_id).first()
    if tecnico is None:
        raise TecnicoNoEncontrado("No existe ese técnico.")
    return tecnico


def tecnicos(*, estado: str | None = None) -> QuerySet[Tecnico]:
    """Lista para Operaciones, del más reciente al más antiguo."""
    consulta = _con_todo().order_by("-creado_en")
    if estado:
        consulta = consulta.filter(estado=EstadoTecnico(estado).value)
    return consulta


def perfil_publico(tecnico_id: UUID | str) -> Tecnico:
    """Lo que ve un cliente. Solo existen para él los técnicos activos."""
    tecnico = _con_todo().filter(id=tecnico_id, estado=EstadoTecnico.ACTIVO.value).first()
    if tecnico is None:
        raise TecnicoNoEncontrado("No existe ese técnico.")
    return tecnico


def fotos_de(tecnico: Tecnico) -> QuerySet[PortafolioFoto]:
    return PortafolioFoto.objects.filter(tecnico=tecnico)


def documento_visible_para(usuario, documento_id: UUID | str) -> TecnicoDocumento:
    """Un documento privado lo ven solo Operaciones y el técnico dueño."""
    consulta = TecnicoDocumento.objects.select_related("tecnico").filter(id=documento_id)
    if usuario.rol != Rol.OPS:
        consulta = consulta.filter(tecnico__usuario=usuario)
    documento = consulta.first()
    if documento is None or not documento.archivo:
        raise DocumentoNoEncontrado("No existe ese documento.")
    return documento


def faltantes(tecnico: Tecnico, *, para_aprobar: bool = False) -> list[str]:
    """Qué le falta al técnico para quedar aprobado (ver dominio/requisitos.py)."""
    # Los técnicos que salen de este archivo ya traen el dato del mandato anotado.
    mandato = getattr(tecnico, "mandato_sunat", None)
    if mandato is None:
        mandato = cuentas.tiene_mandato_sunat(tecnico.usuario)
    return requisitos.requisitos_pendientes(
        documentos={d.tipo: d.estado for d in tecnico.documentos.all()},
        oficios=len(tecnico.oficios_elegidos.all()),
        fotos=len(tecnico.fotos.all()),
        mandato_sunat=mandato,
        para_aprobar=para_aprobar,
    )
