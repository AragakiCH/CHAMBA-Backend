"""Canal para pruebas: guarda lo enviado en una lista para que el test lo lea."""

from dataclasses import dataclass

from .base import Envio


@dataclass(frozen=True, slots=True)
class MensajeEnviado:
    celular: str
    codigo: str


ENVIADOS: list[MensajeEnviado] = []


class CanalMemoria:
    def enviar_codigo(self, *, celular: str, codigo: str) -> Envio:
        ENVIADOS.append(MensajeEnviado(celular, codigo))
        return Envio(canal="whatsapp", id_mensaje=f"prueba-{len(ENVIADOS)}")
