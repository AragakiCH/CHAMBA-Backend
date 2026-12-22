"""Cliente del Cloud API de WhatsApp (Meta) para enviar el código de ingreso.

Usa una plantilla de categoría "autenticación" con botón "Copiar código". El texto de
la plantilla lo pone Meta; aquí solo se envía el código, que va dos veces: en el cuerpo
y en el botón.

Pendiente de probar contra Meta: hace falta el número, el token y la plantilla aprobada.
"""

import httpx

from .base import Envio, ErrorDeEnvio

URL_BASE = "https://graph.facebook.com"
ESPERA_MAXIMA_S = 10


class CanalWhatsApp:
    def __init__(
        self,
        *,
        token: str,
        id_del_numero: str,
        plantilla: str,
        idioma: str,
        version: str,
        cliente: httpx.Client | None = None,
    ) -> None:
        if not token or not id_del_numero:
            raise ErrorDeEnvio("Faltan WHATSAPP_TOKEN o WHATSAPP_ID_DEL_NUMERO en el entorno.")
        self._token = token
        self._url = f"{URL_BASE}/{version}/{id_del_numero}/messages"
        self._plantilla = plantilla
        self._idioma = idioma
        self._cliente = cliente  # solo las pruebas pasan uno; si no, se abre uno por envío

    def enviar_codigo(self, *, celular: str, codigo: str) -> Envio:
        cuerpo = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": celular.lstrip("+"),  # Meta lo pide sin el signo +
            "type": "template",
            "template": {
                "name": self._plantilla,
                "language": {"code": self._idioma},
                "components": [
                    {"type": "body", "parameters": [{"type": "text", "text": codigo}]},
                    {
                        "type": "button",
                        "sub_type": "url",
                        "index": "0",
                        "parameters": [{"type": "text", "text": codigo}],
                    },
                ],
            },
        }
        try:
            respuesta = self._post(cuerpo)
        except httpx.HTTPError as error:
            raise ErrorDeEnvio(f"No se pudo conectar con Meta: {type(error).__name__}") from error

        if respuesta.status_code >= 400:
            raise ErrorDeEnvio(
                f"Meta rechazó el envío ({respuesta.status_code}): {_motivo(respuesta)}"
            )
        try:
            id_mensaje = respuesta.json()["messages"][0]["id"]
        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise ErrorDeEnvio("Meta respondió sin identificador de mensaje.") from error
        return Envio(canal="whatsapp", id_mensaje=id_mensaje)

    def _post(self, cuerpo: dict) -> httpx.Response:
        cabeceras = {"Authorization": f"Bearer {self._token}"}
        if self._cliente is not None:
            return self._cliente.post(self._url, json=cuerpo, headers=cabeceras)
        with httpx.Client(timeout=ESPERA_MAXIMA_S) as cliente:
            return cliente.post(self._url, json=cuerpo, headers=cabeceras)


def _motivo(respuesta: httpx.Response) -> str:
    """Mensaje de error de Meta. No incluye lo que se envió, así que no expone el código."""
    try:
        return str(respuesta.json()["error"]["message"])
    except (ValueError, KeyError, TypeError):
        return "sin detalle"
