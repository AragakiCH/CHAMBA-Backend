"""Pruebas del ingreso por OTP y de la sesión, de punta a punta por la API."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from apps.cuentas import services
from apps.cuentas.dominio import otp
from apps.cuentas.models import CodigoOtp, Usuario
from apps.cuentas.tasks import limpiar_codigos
from apps.notificaciones.canales import memoria

from .conftest import CELULAR

pytestmark = pytest.mark.django_db

SOLICITAR = "/api/v1/auth/otp/solicitar"
VERIFICAR = "/api/v1/auth/otp/verificar"
RENOVAR = "/api/v1/auth/sesion/renovar"


def verificar(cliente_http, codigo: str, celular: str = CELULAR):
    return cliente_http.post(VERIFICAR, {"celular": celular, "codigo": codigo})


def envejecer_codigos(**tiempo) -> None:
    """Hace como si los códigos se hubieran pedido hace un rato."""
    CodigoOtp.objects.update(creado_en=timezone.now() - timedelta(**tiempo))


# ------------------------------------------------------------------ solicitar
def test_solicitar_guarda_la_huella_y_envia_el_codigo(pedir_codigo):
    codigo = pedir_codigo("987 654 321")

    registro = CodigoOtp.objects.get()
    assert registro.celular == CELULAR  # se guarda normalizado
    assert len(codigo) == 6
    assert codigo not in registro.codigo_hash
    assert registro.intentos == 0
    assert registro.usado_en is None
    assert timedelta(minutes=4) < registro.expira_en - timezone.now() <= timedelta(minutes=5)
    # La tarea anotó por dónde salió y el identificador del proveedor.
    assert registro.canal == "whatsapp"
    assert registro.id_mensaje == "prueba-1"
    assert memoria.ENVIADOS[-1].celular == CELULAR


def test_solicitar_responde_igual_exista_o_no_la_cuenta(cliente_http):
    Usuario.objects.create_user("+51999111222")
    con_cuenta = cliente_http.post(SOLICITAR, {"celular": "999111222"})
    sin_cuenta = cliente_http.post(SOLICITAR, {"celular": "987654321"})
    assert con_cuenta.status_code == sin_cuenta.status_code == 200
    assert con_cuenta.json() == sin_cuenta.json()
    assert Usuario.objects.count() == 1  # pedir un código no crea cuentas


def test_solicitar_no_devuelve_el_codigo(cliente_http, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        respuesta = cliente_http.post(SOLICITAR, {"celular": CELULAR})
    assert memoria.ENVIADOS[-1].codigo not in respuesta.content.decode()


def test_solicitar_con_un_numero_que_no_es_celular(cliente_http):
    respuesta = cliente_http.post(SOLICITAR, {"celular": "014445566"})
    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == "celular_invalido"
    assert not CodigoOtp.objects.exists()


def test_solicitar_sin_celular(cliente_http):
    respuesta = cliente_http.post(SOLICITAR, {})
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "validacion"


def test_un_codigo_por_minuto(cliente_http, pedir_codigo):
    pedir_codigo()
    respuesta = cliente_http.post(SOLICITAR, {"celular": CELULAR})
    assert respuesta.status_code == 429
    cuerpo = respuesta.json()
    assert cuerpo["codigo"] == "demasiados_envios"
    assert 55 <= cuerpo["detalles"]["reintentar_en"] <= 60
    assert CodigoOtp.objects.count() == 1

    envejecer_codigos(seconds=61)
    pedir_codigo()
    assert CodigoOtp.objects.count() == 2


def test_el_limite_es_por_numero(pedir_codigo):
    pedir_codigo("987654321")
    pedir_codigo("999111222")  # otro número no espera
    assert CodigoOtp.objects.count() == 2


def test_cinco_codigos_por_hora(cliente_http, pedir_codigo):
    for _ in range(5):
        pedir_codigo()
        envejecer_codigos(minutes=2)

    respuesta = cliente_http.post(SOLICITAR, {"celular": CELULAR})
    assert respuesta.status_code == 429
    assert respuesta.json()["detalles"]["reintentar_en"] > 50 * 60


# ------------------------------------------------------------------ verificar
def test_el_primer_ingreso_crea_la_cuenta(cliente_http, pedir_codigo):
    codigo = pedir_codigo()
    respuesta = verificar(cliente_http, codigo)

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["es_nuevo"] is True
    assert cuerpo["usuario"]["celular"] == CELULAR
    assert cuerpo["usuario"]["rol"] == "cliente"
    assert cuerpo["usuario"]["perfil_completo"] is False

    usuario = Usuario.objects.get()
    assert usuario.verificado_en is not None
    assert not usuario.has_usable_password()
    assert str(AccessToken(cuerpo["acceso"])["user_id"]) == str(usuario.id)
    assert CodigoOtp.objects.get().usado_en is not None


def test_el_segundo_ingreso_usa_la_misma_cuenta(cliente_http, pedir_codigo):
    verificar(cliente_http, pedir_codigo())
    envejecer_codigos(minutes=2)
    respuesta = verificar(cliente_http, pedir_codigo())

    assert respuesta.json()["es_nuevo"] is False
    assert Usuario.objects.count() == 1


def test_el_codigo_se_acepta_con_espacios(cliente_http, pedir_codigo):
    codigo = pedir_codigo()
    respuesta = verificar(cliente_http, f"{codigo[:3]} {codigo[3:]}", celular="987 654 321")
    assert respuesta.status_code == 200


def test_un_codigo_sirve_una_sola_vez(cliente_http, pedir_codigo):
    codigo = pedir_codigo()
    assert verificar(cliente_http, codigo).status_code == 200
    segunda = verificar(cliente_http, codigo)
    assert segunda.status_code == 422
    assert segunda.json()["codigo"] == "codigo_invalido"


def test_un_codigo_vencido_no_sirve(cliente_http, pedir_codigo):
    codigo = pedir_codigo()
    CodigoOtp.objects.update(expira_en=timezone.now() - timedelta(seconds=1))
    assert verificar(cliente_http, codigo).status_code == 422
    assert not Usuario.objects.exists()


def test_el_codigo_de_otro_numero_no_sirve(cliente_http, pedir_codigo):
    codigo = pedir_codigo("987654321")
    pedir_codigo("999111222")
    assert verificar(cliente_http, codigo, celular="999111222").status_code == 422


def test_solo_vale_el_ultimo_codigo_pedido(cliente_http, pedir_codigo):
    primero = pedir_codigo()
    envejecer_codigos(minutes=2)
    segundo = pedir_codigo()
    if primero != segundo:  # uno en un millón: los dos códigos salieron iguales
        assert verificar(cliente_http, primero).status_code == 422
    assert verificar(cliente_http, segundo).status_code == 200


def test_al_quinto_intento_fallido_el_codigo_se_bloquea(cliente_http, pedir_codigo):
    codigo = pedir_codigo()
    equivocado = "000000" if codigo != "000000" else "111111"
    for _ in range(otp.MAX_INTENTOS):
        assert verificar(cliente_http, equivocado).status_code == 422
    assert CodigoOtp.objects.get().intentos == otp.MAX_INTENTOS

    # Ya ni el código correcto sirve: hay que pedir otro.
    assert verificar(cliente_http, codigo).status_code == 422
    assert not Usuario.objects.exists()


def test_el_error_es_el_mismo_para_todo_fallo(cliente_http, pedir_codigo):
    sin_codigo_pedido = verificar(cliente_http, "123456").json()
    codigo = pedir_codigo()
    equivocado = verificar(cliente_http, "000000" if codigo != "000000" else "111111").json()
    CodigoOtp.objects.update(expira_en=timezone.now() - timedelta(seconds=1))
    vencido = verificar(cliente_http, codigo).json()
    assert sin_codigo_pedido == equivocado == vencido


def test_una_cuenta_suspendida_no_entra(cliente_http, pedir_codigo):
    Usuario.objects.create_user(CELULAR, is_active=False)
    respuesta = verificar(cliente_http, pedir_codigo())
    assert respuesta.status_code == 403
    assert respuesta.json()["codigo"] == "cuenta_suspendida"


# ------------------------------------------------------------------ sesión
def test_con_el_token_de_acceso_se_entra_a_la_api(cliente_http, pedir_codigo):
    tokens = verificar(cliente_http, pedir_codigo()).json()

    sin_token = cliente_http.get("/api/v1/yo")
    assert sin_token.status_code == 401
    assert set(sin_token.json()) == {"codigo", "mensaje", "detalles"}

    cliente_http.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['acceso']}")
    con_token = cliente_http.get("/api/v1/yo")
    assert con_token.status_code == 200
    assert con_token.json()["celular"] == CELULAR


def test_un_token_inventado_no_entra(cliente_http):
    cliente_http.credentials(HTTP_AUTHORIZATION="Bearer no-soy-un-token")
    respuesta = cliente_http.get("/api/v1/yo")
    assert respuesta.status_code == 401
    assert respuesta.json()["codigo"] == "token_not_valid"


def test_el_refresco_no_sirve_como_token_de_acceso(cliente_http, pedir_codigo):
    tokens = verificar(cliente_http, pedir_codigo()).json()
    cliente_http.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['refresco']}")
    assert cliente_http.get("/api/v1/yo").status_code == 401


def test_renovar_entrega_un_par_nuevo(cliente_http, pedir_codigo):
    tokens = verificar(cliente_http, pedir_codigo()).json()
    respuesta = cliente_http.post(RENOVAR, {"refresco": tokens["refresco"]})

    assert respuesta.status_code == 200
    nuevos = respuesta.json()
    assert set(nuevos) == {"acceso", "refresco"}
    cliente_http.credentials(HTTP_AUTHORIZATION=f"Bearer {nuevos['acceso']}")
    assert cliente_http.get("/api/v1/yo").status_code == 200


@pytest.mark.parametrize("refresco", ["basura", "a.b.c"])
def test_renovar_con_un_refresco_que_no_sirve(cliente_http, refresco):
    respuesta = cliente_http.post(RENOVAR, {"refresco": refresco})
    assert respuesta.status_code == 401
    assert respuesta.json()["codigo"] == "sesion_invalida"


def test_el_token_de_acceso_no_sirve_para_renovar(cliente_http, pedir_codigo):
    tokens = verificar(cliente_http, pedir_codigo()).json()
    assert cliente_http.post(RENOVAR, {"refresco": tokens["acceso"]}).status_code == 401


def test_un_refresco_vencido_no_renueva(cliente_http):
    usuario = Usuario.objects.create_user(CELULAR)
    vencido = RefreshToken.for_user(usuario)
    vencido.set_exp(lifetime=-timedelta(seconds=1))
    assert cliente_http.post(RENOVAR, {"refresco": str(vencido)}).status_code == 401


def test_una_cuenta_suspendida_pierde_la_sesion(cliente_http, sesion_de):
    cliente, usuario = sesion_de()
    refresco = services._emitir_tokens(usuario).refresco
    usuario.is_active = False
    usuario.save()

    assert cliente.get("/api/v1/yo").status_code == 401
    assert cliente_http.post(RENOVAR, {"refresco": refresco}).status_code == 401


def test_los_tiempos_de_la_sesion(settings):
    assert settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"] == timedelta(minutes=15)
    assert settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"] == timedelta(days=30)


# ------------------------------------------------------------------ limpieza diaria
def test_limpiar_codigos_borra_usados_y_vencidos_de_mas_de_una_hora():
    ahora = timezone.now()

    def crear(*, hace: timedelta, usado: bool = False, vencido: bool = False) -> CodigoOtp:
        registro = CodigoOtp.objects.create(
            celular=CELULAR,
            codigo_hash="x" * 64,
            expira_en=ahora - timedelta(minutes=1) if vencido else ahora + timedelta(minutes=5),
            usado_en=ahora if usado else None,
        )
        CodigoOtp.objects.filter(id=registro.id).update(creado_en=ahora - hace)
        return registro

    usado_viejo = crear(hace=timedelta(hours=3), usado=True)
    vencido_viejo = crear(hace=timedelta(hours=2), vencido=True)
    vencido_reciente = crear(hace=timedelta(minutes=30), vencido=True)
    vigente = crear(hace=timedelta(minutes=1))

    assert limpiar_codigos() == 2
    quedan = set(CodigoOtp.objects.values_list("id", flat=True))
    assert quedan == {vencido_reciente.id, vigente.id}
    assert usado_viejo.id not in quedan and vencido_viejo.id not in quedan


def test_la_limpieza_esta_programada_a_las_3_30(settings):
    tarea = settings.CELERY_BEAT_SCHEDULE["limpiar-codigos"]
    assert tarea["task"] == "apps.cuentas.tasks.limpiar_codigos"
    assert (tarea["schedule"].hour, tarea["schedule"].minute) == ({3}, {30})
