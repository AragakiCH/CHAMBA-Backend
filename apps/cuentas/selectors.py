"""Consultas de lectura de cuentas. Cada una filtra por el usuario dueño de los datos."""

from django.db.models import Exists, OuterRef, QuerySet

from .dominio import perfil
from .dominio.consentimientos import TipoDeConsentimiento
from .dominio.errores import DireccionNoEncontrada
from .models import Consentimiento, Direccion, Dispositivo, Usuario


def direcciones_de(usuario: Usuario) -> QuerySet[Direccion]:
    return Direccion.objects.filter(usuario=usuario)


def direccion_de(usuario: Usuario, direccion_id) -> Direccion:
    """Una dirección guardada de ese usuario. Las de otros no existen para él."""
    direccion = direcciones_de(usuario).filter(id=direccion_id).first()
    if direccion is None:
        raise DireccionNoEncontrada("Esa dirección no está entre las tuyas.")
    return direccion


def tiene_perfil_completo(usuario: Usuario) -> bool:
    """Con nombre y documento ya se le puede emitir una boleta."""
    return perfil.perfil_completo(nombre=usuario.nombre, documento=usuario.documento)


def dispositivos_de(usuario: Usuario) -> QuerySet[Dispositivo]:
    return Dispositivo.objects.filter(usuario=usuario)


def consentimientos_vigentes(usuario: Usuario) -> QuerySet[Consentimiento]:
    return Consentimiento.objects.filter(usuario=usuario, revocado_en__isnull=True)


def tiene_consentimiento(usuario: Usuario, tipo: TipoDeConsentimiento) -> bool:
    """True si el usuario tiene vigente ese consentimiento."""
    return consentimientos_vigentes(usuario).filter(tipo=TipoDeConsentimiento(tipo).value).exists()


def tiene_mandato_sunat(usuario: Usuario) -> bool:
    """True si el usuario autorizó a CHAMBA a emitir boletas a su nombre."""
    return tiene_consentimiento(usuario, TipoDeConsentimiento.MANDATO_SUNAT)


def con_mandato_sunat(campo_del_usuario: str) -> Exists:
    """Lo mismo que `tiene_mandato_sunat`, pero para anotar una consulta de otra tabla.

    `campo_del_usuario` es el campo de esa tabla que guarda el id del usuario. Así una
    lista de muchos técnicos trae el dato en la misma consulta, en vez de una por fila:

        Tecnico.objects.annotate(mandato_sunat=con_mandato_sunat("usuario_id"))
    """
    return Exists(
        Consentimiento.objects.filter(
            usuario_id=OuterRef(campo_del_usuario),
            tipo=TipoDeConsentimiento.MANDATO_SUNAT.value,
            revocado_en__isnull=True,
        )
    )
