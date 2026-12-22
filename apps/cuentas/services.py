"""Casos de uso de cuentas: todo lo que escribe en sus tablas pasa por aquí.

Cada función es un caso de uso completo. Abre su transacción, aplica las reglas del
dominio y deja los avisos para después del commit. No sabe nada de HTTP.
"""

from dataclasses import dataclass
from uuid import UUID

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.comun.roles import Rol

from .dominio import celular as dominio_celular
from .dominio import otp, perfil
from .dominio.consentimientos import TipoDeConsentimiento
from .dominio.errores import (
    CodigoInvalido,
    ConsentimientoNoVigente,
    CuentaSuspendida,
    DemasiadosEnvios,
    DispositivoNoEncontrado,
    DocumentoBloqueado,
    SesionInvalida,
)
from .models import CodigoOtp, Consentimiento, Dispositivo, Usuario


@dataclass(frozen=True, slots=True)
class Tokens:
    acceso: str  # JWT corto: va en la cabecera Authorization de cada petición
    refresco: str  # dura semanas: solo sirve para pedir un acceso nuevo


@dataclass(frozen=True, slots=True)
class Sesion:
    usuario: Usuario
    tokens: Tokens
    es_nuevo: bool  # la app lo usa para mostrar el registro en vez del inicio


# ------------------------------------------------------------------ ingreso por OTP
def solicitar_otp(*, celular: str) -> None:
    """Genera un código, guarda su huella y lo manda a la cola de envío.

    No dice si el número ya tiene cuenta: la respuesta es igual para todos.
    """
    numero = dominio_celular.normalizar(celular)
    ahora = timezone.now()

    with transaction.atomic():
        envios = CodigoOtp.objects.filter(
            celular=numero, creado_en__gt=ahora - otp.VENTANA_DE_ENVIOS
        ).values_list("creado_en", flat=True)
        espera = otp.segundos_para_reenviar(ahora, envios)
        if espera:
            raise DemasiadosEnvios(espera)

        codigo = otp.generar()
        registro = CodigoOtp.objects.create(
            celular=numero,
            codigo_hash=otp.huella(numero, codigo, _secreto()),
            expira_en=otp.vence_en(ahora),
        )
        # El envío sale solo si la transacción se confirma.
        transaction.on_commit(lambda: _encolar_envio(registro.id, numero, codigo))


def verificar_otp(*, celular: str, codigo: str) -> Sesion:
    """Comprueba el código y abre la sesión. Si el celular es nuevo, crea su usuario."""
    numero = dominio_celular.normalizar(celular)
    solo_digitos = "".join(c for c in codigo if c.isdigit())
    ahora = timezone.now()
    usuario, es_nuevo = None, False

    with transaction.atomic():
        # Bloquea la fila: dos verificaciones a la vez no pueden usar el mismo código.
        registro = (
            CodigoOtp.objects.select_for_update()
            .filter(celular=numero, usado_en__isnull=True, expira_en__gt=ahora)
            .order_by("-creado_en")
            .first()
        )
        valido = (
            registro is not None
            and registro.intentos < otp.MAX_INTENTOS
            and otp.coincide(registro.codigo_hash, numero, solo_digitos, _secreto())
        )
        if registro is not None:
            if valido:
                registro.usado_en = ahora
            else:
                registro.intentos = min(registro.intentos + 1, otp.MAX_INTENTOS)
            registro.save(update_fields=["usado_en", "intentos", "actualizado_en"])
        if valido:
            usuario, es_nuevo = _usuario_verificado(numero, ahora)

    if not valido:
        # Fuera de la transacción a propósito: el intento fallido ya quedó contado.
        raise CodigoInvalido()
    if not usuario.is_active:
        raise CuentaSuspendida()
    return Sesion(usuario=usuario, tokens=_emitir_tokens(usuario), es_nuevo=es_nuevo)


def renovar_sesion(*, refresco: str) -> Tokens:
    """Cambia un token de refresco vigente por un par nuevo."""
    try:
        token = RefreshToken(refresco)
        usuario_id = token["user_id"]
    except (TokenError, KeyError):
        raise SesionInvalida() from None
    usuario = Usuario.objects.filter(id=usuario_id, is_active=True).first()
    if usuario is None:
        raise SesionInvalida()
    return _emitir_tokens(usuario)


def registrar_envio(*, otp_id: UUID | str, canal: str, id_mensaje: str) -> None:
    """Anota por qué canal salió el código y el identificador que devolvió el proveedor."""
    CodigoOtp.objects.filter(id=otp_id).update(
        canal=canal, id_mensaje=id_mensaje, actualizado_en=timezone.now()
    )


def limpiar_codigos() -> int:
    """Borra los códigos usados o vencidos. Devuelve cuántos borró.

    Deja los de la última hora, porque con ellos se cuenta el límite de reenvíos.
    """
    ahora = timezone.now()
    borrados, _ = (
        CodigoOtp.objects.filter(creado_en__lt=ahora - otp.VENTANA_DE_ENVIOS)
        .filter(Q(usado_en__isnull=False) | Q(expira_en__lt=ahora))
        .delete()
    )
    return borrados


# ------------------------------------------------------------------ perfil
def actualizar_perfil(
    usuario: Usuario,
    *,
    nombre: str | None = None,
    documento: str | None = None,
    email: str | None = None,
    distrito: str | None = None,
) -> Usuario:
    """Cambia solo los datos que llegan. El celular y el rol no se cambian desde aquí.

    Un técnico no puede cambiar su documento: con ese DNI lo verificó Operaciones.
    """
    cambios = {}
    if nombre is not None:
        cambios["nombre"] = nombre.strip()
    if documento is not None:
        cambios["documento"] = perfil.normalizar_documento(documento)
        if usuario.rol == Rol.TECNICO and cambios["documento"] != usuario.documento:
            raise DocumentoBloqueado()
    if email is not None:
        cambios["email"] = email.strip().lower()
    if distrito is not None:
        cambios["distrito"] = distrito.strip()

    if cambios:
        for campo, valor in cambios.items():
            setattr(usuario, campo, valor)
        usuario.save(update_fields=[*cambios, "actualizado_en"])
    return usuario


def cambiar_rol(usuario: Usuario, *, rol: Rol) -> Usuario:
    """Cambia el rol de la cuenta. Un celular tiene un solo rol.

    No se llama desde la API de cuentas: lo usan otras apps dentro de su propio caso de
    uso, por ejemplo `tecnicos` cuando un cliente se registra como técnico.
    """
    usuario.rol = Rol(rol).value
    usuario.save(update_fields=["rol", "actualizado_en"])
    return usuario


# ------------------------------------------------------------------ dispositivos
def registrar_dispositivo(usuario: Usuario, *, token_push: str) -> Dispositivo:
    """Guarda el token de push de esta instalación.

    Si el token ya existía (otra cuenta usó el mismo teléfono), pasa al usuario actual.
    """
    dispositivo, _ = Dispositivo.objects.update_or_create(
        token_push=token_push, defaults={"usuario": usuario}
    )
    return dispositivo


def quitar_dispositivo(usuario: Usuario, *, dispositivo_id: UUID | str) -> None:
    """Al cerrar sesión, la app quita su dispositivo para dejar de recibir push."""
    borrados, _ = Dispositivo.objects.filter(usuario=usuario, id=dispositivo_id).delete()
    if not borrados:
        raise DispositivoNoEncontrado("Ese dispositivo no está registrado en tu cuenta.")


# ------------------------------------------------------------------ consentimientos
def otorgar_consentimiento(usuario: Usuario, *, tipo: TipoDeConsentimiento) -> Consentimiento:
    """Registra el consentimiento. Si ya estaba vigente, devuelve el mismo."""
    filtro = {"usuario": usuario, "tipo": TipoDeConsentimiento(tipo).value}
    vigente = Consentimiento.objects.filter(revocado_en__isnull=True, **filtro).first()
    if vigente is not None:
        return vigente
    try:
        with transaction.atomic():
            return Consentimiento.objects.create(**filtro)
    except IntegrityError:
        # Dos peticiones a la vez: la otra lo creó primero.
        return Consentimiento.objects.get(revocado_en__isnull=True, **filtro)


def revocar_consentimiento(usuario: Usuario, *, tipo: TipoDeConsentimiento) -> None:
    """Anota la fecha de revocación. La fila se conserva como constancia."""
    ahora = timezone.now()
    revocados = Consentimiento.objects.filter(
        usuario=usuario, tipo=TipoDeConsentimiento(tipo).value, revocado_en__isnull=True
    ).update(revocado_en=ahora, actualizado_en=ahora)
    if not revocados:
        raise ConsentimientoNoVigente("No tienes ese consentimiento vigente.")


# ------------------------------------------------------------------ internos
def _secreto() -> bytes:
    return settings.OTP_SECRETO.encode()


def _encolar_envio(otp_id: UUID, celular: str, codigo: str) -> None:
    # Import local: tasks.py ya importa este módulo.
    from .tasks import enviar_otp

    enviar_otp.delay(str(otp_id), celular, codigo)


def _usuario_verificado(celular: str, ahora) -> tuple[Usuario, bool]:
    """Devuelve el usuario de ese celular, creándolo si es su primer ingreso."""
    usuario = Usuario.objects.filter(celular=celular).first()
    if usuario is None:
        return Usuario.objects.create_user(celular, verificado_en=ahora), True
    if usuario.verificado_en is None:
        usuario.verificado_en = ahora
        usuario.save(update_fields=["verificado_en", "actualizado_en"])
    return usuario, False


def _emitir_tokens(usuario: Usuario) -> Tokens:
    refresco = RefreshToken.for_user(usuario)
    return Tokens(acceso=str(refresco.access_token), refresco=str(refresco))
