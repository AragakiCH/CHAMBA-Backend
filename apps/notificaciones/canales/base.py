"""La interfaz que cumple todo canal capaz de entregar un código de ingreso."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Envio:
    canal: str  # "whatsapp" o "sms": lo que se guarda en codigos_otp.canal
    id_mensaje: str  # identificador del proveedor; vacío si no da uno


class CanalDeCodigos(Protocol):
    def enviar_codigo(self, *, celular: str, codigo: str) -> Envio:
        """Entrega el código al celular (formato +51987654321).

        Lanza ErrorDeEnvio si el proveedor lo rechaza o no responde.
        """
        ...


class ErrorDeEnvio(Exception):
    """El proveedor no aceptó el mensaje. El texto nunca incluye el código."""
