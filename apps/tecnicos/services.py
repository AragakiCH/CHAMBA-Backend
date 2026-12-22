"""Casos de uso de técnicos: todo lo que escribe en sus tablas pasa por aquí.

Hay dos grupos: lo que hace el técnico con su propia cuenta y lo que hace Operaciones
sobre un técnico. Lo segundo siempre deja rastro en la auditoría.
"""

from collections.abc import Iterable, Sequence
from datetime import date
from uuid import UUID

from django.db import IntegrityError, transaction

from apps.comun import archivos, auditoria
from apps.comun.almacenes import almacen_privado, almacen_publico
from apps.comun.errores import ReglaIncumplida
from apps.comun.niveles import Nivel
from apps.comun.roles import Rol
from apps.cuentas import services as cuentas
from apps.solicitudes import selectors as catalogo

from . import selectors
from .dominio import examen, requisitos, ruc
from .dominio import oficios as dominio_oficios
from .dominio.errores import (
    DniRequerido,
    DocumentoNoEncontrado,
    ExamenNoAprobado,
    FotoNoEncontrada,
    OficiosInvalidos,
    RequisitosIncompletos,
    RolNoAdmiteRegistro,
    TecnicoNoActivo,
    TecnicoNoEncontrado,
    TerminosNoAceptados,
    YaEsTecnico,
)
from .dominio.estados import (
    AccionDeOps,
    EstadoTecnico,
    puede_conectarse,
    siguiente,
    suspende_por_strikes,
)
from .dominio.requisitos import EstadoDeDocumento, TipoDeDocumento
from .models import PortafolioFoto, Strike, Tecnico, TecnicoDocumento, TecnicoOficio

LARGO_DNI = 8


# ====================================================================== el técnico
def registrar(
    usuario,
    *,
    nombre: str,
    dni: str,
    distrito: str,
    oficios: Iterable[str],
    acepta_terminos: bool,
) -> Tecnico:
    """Convierte una cuenta de cliente en técnico y la deja en revisión.

    Un celular tiene un solo rol: desde aquí esa cuenta ya no pide servicios.
    """
    if Tecnico.objects.filter(usuario=usuario).exists():
        raise YaEsTecnico("Esta cuenta ya está registrada como técnico.")
    if usuario.rol != Rol.CLIENTE:
        raise RolNoAdmiteRegistro("Solo una cuenta de cliente puede registrarse como técnico.")
    if not acepta_terminos:
        raise TerminosNoAceptados(
            "Para registrarte debes aceptar los términos: cero efectivo, strikes por fuga "
            "y mandato de gestión tributaria."
        )
    dni_limpio = "".join(c for c in dni if c not in " -.")
    if not dni_limpio.isdigit() or len(dni_limpio) != LARGO_DNI:
        raise DniRequerido("Un técnico se registra con su DNI de 8 dígitos.")
    categorias = _categorias_de(oficios)

    try:
        with transaction.atomic():
            cuentas.actualizar_perfil(
                usuario, nombre=nombre, documento=dni_limpio, distrito=distrito
            )
            cuentas.cambiar_rol(usuario, rol=Rol.TECNICO)
            tecnico = Tecnico.objects.create(usuario=usuario)
            _guardar_oficios(tecnico, categorias)
    except IntegrityError:
        raise YaEsTecnico("Esta cuenta ya está registrada como técnico.") from None
    return selectors.tecnico_por_id(tecnico.id)


def actualizar_datos(
    tecnico: Tecnico,
    *,
    ruc10: str | None = None,
    cuenta_banco: str | None = None,
    oficios: Iterable[str] | None = None,
) -> Tecnico:
    """Cambia el RUC, la cuenta bancaria o los oficios. Solo lo que llega."""
    cambios = {}
    if ruc10 is not None:
        cambios["ruc10"] = ruc.validar_ruc10(ruc10, dni=tecnico.usuario.documento)
    if cuenta_banco is not None:
        cambios["cuenta_banco"] = cuenta_banco.strip()
    categorias = _categorias_de(oficios) if oficios is not None else None

    with transaction.atomic():
        if cambios:
            for campo, valor in cambios.items():
                setattr(tecnico, campo, valor)
            tecnico.save(update_fields=[*cambios, "actualizado_en"])
        if categorias is not None:
            TecnicoOficio.objects.filter(tecnico=tecnico).delete()
            _guardar_oficios(tecnico, categorias)
    return selectors.tecnico_por_id(tecnico.id)


def cambiar_conexion(tecnico: Tecnico, *, en_linea: bool) -> Tecnico:
    """El técnico se conecta para recibir solicitudes o se desconecta."""
    if en_linea and not puede_conectarse(tecnico.estado):
        raise TecnicoNoActivo(
            "Solo un técnico activo puede conectarse.", detalles={"estado": tecnico.estado}
        )
    tecnico.en_linea = en_linea
    tecnico.save(update_fields=["en_linea", "actualizado_en"])
    return tecnico


def subir_documento(tecnico: Tecnico, *, tipo: str, archivo) -> TecnicoDocumento:
    """Guarda el DNI, la selfie o los antecedentes. Vuelve a quedar pendiente de revisión.

    Si ya había uno de ese tipo, lo reemplaza y borra el archivo anterior.
    """
    extension = _validar_subida(archivo, requisitos.formatos_de(tipo))
    archivo.name = f"{tipo}.{extension}"

    with transaction.atomic():
        documento = (
            TecnicoDocumento.objects.select_for_update().filter(tecnico=tecnico, tipo=tipo).first()
        )
        anterior = documento.archivo.name if documento and documento.archivo else None
        if documento is None:
            documento = TecnicoDocumento(tecnico=tecnico, tipo=tipo)
        documento.archivo = archivo
        documento.estado = EstadoDeDocumento.PENDIENTE.value
        documento.vence_en = None
        documento.save()
        if anterior:
            transaction.on_commit(lambda: almacen_privado().delete(anterior))
    return documento


def rendir_examen(tecnico: Tecnico, *, respuestas: Sequence[int]) -> TecnicoDocumento:
    """Califica el examen. Si aprueba, queda registrado como un documento más."""
    if not examen.aprobado(respuestas):
        # No se dice cuál falló: el técnico puede volver a intentarlo.
        raise ExamenNoAprobado(
            f"Necesitas {len(examen.PREGUNTAS)} de {len(examen.PREGUNTAS)}. "
            "Revisa las respuestas de seguridad y reglas."
        )
    documento, _ = TecnicoDocumento.objects.update_or_create(
        tecnico=tecnico,
        tipo=TipoDeDocumento.EXAMEN.value,
        defaults={"estado": EstadoDeDocumento.APROBADO.value},
    )
    return documento


def agregar_foto(tecnico: Tecnico, *, archivo) -> PortafolioFoto:
    """Suma una foto al portafolio. No queda verificada: eso solo lo da un servicio confirmado."""
    extension = _validar_subida(archivo, requisitos.FORMATOS_DE_FOTO)
    archivo.name = f"foto.{extension}"
    return PortafolioFoto.objects.create(tecnico=tecnico, archivo=archivo)


def cambiar_visibilidad(tecnico: Tecnico, *, foto_id: UUID | str, visible: bool) -> PortafolioFoto:
    foto = _foto_de(tecnico, foto_id)
    foto.visible = visible
    foto.save(update_fields=["visible", "actualizado_en"])
    return foto


def quitar_foto(tecnico: Tecnico, *, foto_id: UUID | str) -> None:
    foto = _foto_de(tecnico, foto_id)
    nombre = foto.archivo.name
    with transaction.atomic():
        foto.delete()
        transaction.on_commit(lambda: almacen_publico().delete(nombre))


# ====================================================================== Operaciones
def aprobar(tecnico_id: UUID | str, *, por) -> Tecnico:
    """Activa al técnico en nivel Base. Exige que no le falte ningún requisito."""
    with transaction.atomic():
        tecnico = _bloquear(tecnico_id)
        nuevo_estado = siguiente(tecnico.estado, AccionDeOps.APROBAR)
        faltan = selectors.faltantes(selectors.tecnico_por_id(tecnico_id), para_aprobar=True)
        if faltan:
            raise RequisitosIncompletos(
                "Todavía no se puede aprobar: falta completar o revisar requisitos.",
                detalles={"faltan": faltan},
            )
        tecnico.estado = nuevo_estado.value
        tecnico.nivel = Nivel.BASE.value
        tecnico.en_linea = True  # como en el simulador: aprobado, ya ve el radar
        tecnico.save(update_fields=["estado", "nivel", "en_linea", "actualizado_en"])
    auditoria.registrar("tecnico.aprobar", por=por, objeto=tecnico)
    return selectors.tecnico_por_id(tecnico_id)


def rechazar(tecnico_id: UUID | str, *, por) -> Tecnico:
    return _cambiar_estado(tecnico_id, AccionDeOps.RECHAZAR, por=por, en_linea=False)


def suspender(tecnico_id: UUID | str, *, por) -> Tecnico:
    return _cambiar_estado(tecnico_id, AccionDeOps.SUSPENDER, por=por, en_linea=False)


def reactivar(tecnico_id: UUID | str, *, por) -> Tecnico:
    return _cambiar_estado(tecnico_id, AccionDeOps.REACTIVAR, por=por, en_linea=True)


def cambiar_nivel(tecnico_id: UUID | str, *, nivel: Nivel, por) -> Tecnico:
    """Base, Pro o Elite. El nivel decide la comisión de las próximas cotizaciones."""
    with transaction.atomic():
        tecnico = _bloquear(tecnico_id)
        anterior = tecnico.nivel
        tecnico.nivel = Nivel(nivel).value
        tecnico.save(update_fields=["nivel", "actualizado_en"])
    auditoria.registrar("tecnico.nivel", por=por, objeto=tecnico, de=anterior, a=tecnico.nivel)
    return selectors.tecnico_por_id(tecnico_id)


def aplicar_strike(tecnico_id: UUID | str, *, motivo: str, por) -> Tecnico:
    """Sanción por fuga. Al tercer strike, un técnico activo queda suspendido."""
    motivo = (motivo or "").strip()
    if not motivo:
        raise ReglaIncumplida("El strike necesita un motivo.")

    with transaction.atomic():
        tecnico = _bloquear(tecnico_id)
        Strike.objects.create(tecnico=tecnico, motivo=motivo, aplicado_por=por)
        total = Strike.objects.filter(tecnico=tecnico).count()
        suspendido = suspende_por_strikes(total) and tecnico.estado == EstadoTecnico.ACTIVO
        if suspendido:
            tecnico.estado = EstadoTecnico.SUSPENDIDO.value
            tecnico.en_linea = False
            tecnico.save(update_fields=["estado", "en_linea", "actualizado_en"])
    auditoria.registrar(
        "tecnico.strike", por=por, objeto=tecnico, total=total, suspendido=suspendido
    )
    return selectors.tecnico_por_id(tecnico_id)


def revisar_documento(
    documento_id: UUID | str,
    *,
    aprobado: bool,
    por,
    vence_en: date | None = None,
) -> TecnicoDocumento:
    """Operaciones aprueba o rechaza un documento. Si lo rechaza, el técnico lo sube de nuevo."""
    with transaction.atomic():
        documento = (
            TecnicoDocumento.objects.select_for_update()
            .filter(id=documento_id)
            .exclude(tipo=TipoDeDocumento.EXAMEN.value)
            .first()
        )
        if documento is None:
            raise DocumentoNoEncontrado("No existe ese documento.")
        documento.estado = (
            EstadoDeDocumento.APROBADO.value if aprobado else EstadoDeDocumento.RECHAZADO.value
        )
        documento.vence_en = vence_en if aprobado else None
        documento.save(update_fields=["estado", "vence_en", "actualizado_en"])
    auditoria.registrar(
        "documento.revisar", por=por, objeto=documento, tipo=documento.tipo, estado=documento.estado
    )
    return documento


# ====================================================================== internos
def _categorias_de(slugs: Iterable[str]) -> list:
    """Las categorías de esos oficios, en el orden pedido: la primera es el oficio principal."""
    pedidos = dominio_oficios.validar_oficios(slugs)
    por_slug = {c.slug: c for c in catalogo.categorias_por_slug(pedidos)}
    desconocidos = [slug for slug in pedidos if slug not in por_slug]
    if desconocidos:
        raise OficiosInvalidos(
            "Hay oficios que no existen.", detalles={"desconocidos": desconocidos}
        )
    return [por_slug[slug] for slug in pedidos]


def _guardar_oficios(tecnico: Tecnico, categorias: list) -> None:
    for categoria in categorias:
        TecnicoOficio.objects.create(tecnico=tecnico, categoria=categoria)


def _validar_subida(archivo, permitidos: Iterable[str]) -> str:
    cabecera = archivo.read(archivos.BYTES_DE_CABECERA)
    archivo.seek(0)
    return archivos.validar(
        nombre=archivo.name or "", tamano=archivo.size, cabecera=cabecera, permitidos=permitidos
    )


def _foto_de(tecnico: Tecnico, foto_id: UUID | str) -> PortafolioFoto:
    foto = PortafolioFoto.objects.filter(tecnico=tecnico, id=foto_id).first()
    if foto is None:
        raise FotoNoEncontrada("Esa foto no está en tu portafolio.")
    return foto


def _bloquear(tecnico_id: UUID | str) -> Tecnico:
    """Trae al técnico bloqueando su fila: dos acciones de Operaciones no se pisan."""
    tecnico = Tecnico.objects.select_for_update().filter(id=tecnico_id).first()
    if tecnico is None:
        raise TecnicoNoEncontrado("No existe ese técnico.")
    return tecnico


def _cambiar_estado(tecnico_id: UUID | str, accion: AccionDeOps, *, por, en_linea: bool) -> Tecnico:
    with transaction.atomic():
        tecnico = _bloquear(tecnico_id)
        anterior = tecnico.estado
        tecnico.estado = siguiente(tecnico.estado, accion).value
        tecnico.en_linea = en_linea
        tecnico.save(update_fields=["estado", "en_linea", "actualizado_en"])
    auditoria.registrar(f"tecnico.{accion}", por=por, objeto=tecnico, de=anterior, a=tecnico.estado)
    return selectors.tecnico_por_id(tecnico_id)
