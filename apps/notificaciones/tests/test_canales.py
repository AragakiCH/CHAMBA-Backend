"""Pruebas de los canales de envío. El de WhatsApp se prueba con un Meta simulado."""

import json
import logging

import httpx
import pytest

from apps.notificaciones import services
from apps.notificaciones.canales import memoria
from apps.notificaciones.canales.base import ErrorDeEnvio
from apps.notificaciones.canales.consola import CanalConsola
from apps.notificaciones.canales.whatsapp import CanalWhatsApp

CELULAR = "+51987654321"
CODIGO = "482913"


def canal_con(manejador) -> CanalWhatsApp:
    """Un canal de WhatsApp cuyo "Meta" es la función `manejador`."""
    return CanalWhatsApp(
        token="token-de-prueba",
        id_del_numero="106540352242922",
        plantilla="codigo_ingreso",
        idioma="es",
        version="v26.0",
        cliente=httpx.Client(transport=httpx.MockTransport(manejador)),
    )


# ------------------------------------------------------------------ WhatsApp
def test_whatsapp_envia_la_plantilla_como_la_pide_meta():
    recibido = {}

    def meta(peticion: httpx.Request) -> httpx.Response:
        recibido["url"] = str(peticion.url)
        recibido["autorizacion"] = peticion.headers["Authorization"]
        recibido["cuerpo"] = json.loads(peticion.content)
        return httpx.Response(
            200,
            json={
                "messaging_product": "whatsapp",
                "contacts": [{"input": "51987654321", "wa_id": "51987654321"}],
                "messages": [{"id": "wamid.HBgLNTE5ODc2NTQzMjE"}],
            },
        )

    envio = canal_con(meta).enviar_codigo(celular=CELULAR, codigo=CODIGO)

    assert envio.canal == "whatsapp"
    assert envio.id_mensaje == "wamid.HBgLNTE5ODc2NTQzMjE"
    assert recibido["url"] == "https://graph.facebook.com/v26.0/106540352242922/messages"
    assert recibido["autorizacion"] == "Bearer token-de-prueba"
    assert recibido["cuerpo"] == {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": "51987654321",
        "type": "template",
        "template": {
            "name": "codigo_ingreso",
            "language": {"code": "es"},
            "components": [
                {"type": "body", "parameters": [{"type": "text", "text": CODIGO}]},
                {
                    "type": "button",
                    "sub_type": "url",
                    "index": "0",
                    "parameters": [{"type": "text", "text": CODIGO}],
                },
            ],
        },
    }


def test_whatsapp_avisa_si_meta_rechaza_el_envio():
    def meta(peticion: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400, json={"error": {"message": "Template name does not exist", "code": 132001}}
        )

    with pytest.raises(ErrorDeEnvio) as error:
        canal_con(meta).enviar_codigo(celular=CELULAR, codigo=CODIGO)
    assert "400" in str(error.value)
    assert "Template name does not exist" in str(error.value)
    assert CODIGO not in str(error.value)  # el código nunca va en un mensaje de error


def test_whatsapp_avisa_si_no_hay_conexion():
    def meta(peticion: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("sin respuesta", request=peticion)

    with pytest.raises(ErrorDeEnvio) as error:
        canal_con(meta).enviar_codigo(celular=CELULAR, codigo=CODIGO)
    assert CODIGO not in str(error.value)


def test_whatsapp_avisa_si_la_respuesta_no_trae_identificador():
    with pytest.raises(ErrorDeEnvio):
        canal_con(lambda peticion: httpx.Response(200, json={"messages": []})).enviar_codigo(
            celular=CELULAR, codigo=CODIGO
        )


def test_whatsapp_no_arranca_sin_credenciales():
    with pytest.raises(ErrorDeEnvio):
        CanalWhatsApp(
            token="", id_del_numero="", plantilla="codigo_ingreso", idioma="es", version="v26.0"
        )


# ------------------------------------------------------------------ consola y memoria
def test_la_consola_escribe_el_codigo_en_el_registro(caplog):
    with caplog.at_level(logging.WARNING):
        envio = CanalConsola().enviar_codigo(celular=CELULAR, codigo=CODIGO)
    assert envio.id_mensaje == ""
    assert CODIGO in caplog.text
    assert CELULAR in caplog.text


# ------------------------------------------------------------------ elección del canal
def test_el_canal_se_elige_por_configuracion(settings):
    memoria.ENVIADOS.clear()
    settings.CANAL_DE_CODIGOS = "memoria"
    services.enviar_codigo_de_ingreso(celular=CELULAR, codigo=CODIGO)
    assert memoria.ENVIADOS == [memoria.MensajeEnviado(CELULAR, CODIGO)]
    memoria.ENVIADOS.clear()


def test_whatsapp_configurado_sin_credenciales_falla_con_un_mensaje_claro(settings):
    settings.CANAL_DE_CODIGOS = "whatsapp"
    settings.WHATSAPP_TOKEN = ""
    with pytest.raises(ErrorDeEnvio, match="WHATSAPP_TOKEN"):
        services.enviar_codigo_de_ingreso(celular=CELULAR, codigo=CODIGO)


def test_canal_desconocido(settings):
    settings.CANAL_DE_CODIGOS = "paloma_mensajera"
    with pytest.raises(ValueError):
        services.enviar_codigo_de_ingreso(celular=CELULAR, codigo=CODIGO)
