"""Código de ingreso (OTP) que se envía por WhatsApp.

El código nunca se guarda: en la base queda solo su huella (HMAC-SHA256 del celular y el
código con un secreto del servidor). Para verificar se calcula la huella de lo que
escribió el usuario y se compara con la guardada.

No confundir con el código de llegada del servicio (solicitudes.codigo), que sí se
guarda legible porque el cliente tiene que volver a verlo en pantalla.
"""

import hashlib
import hmac
import math
import secrets
from collections.abc import Iterable
from datetime import datetime, timedelta
from enum import StrEnum

LARGO = 6
VIGENCIA_MIN = 5  # debe coincidir con el aviso de vencimiento de la plantilla de Meta
MAX_INTENTOS = 5  # por código

# Reenvíos: cada envío cuesta y puede molestar a un tercero.
ESPERA_ENTRE_ENVIOS_S = 60
MAX_ENVIOS_POR_HORA = 5
VENTANA_DE_ENVIOS = timedelta(hours=1)


class Canal(StrEnum):
    WHATSAPP = "whatsapp"
    SMS = "sms"


def generar() -> str:
    """Seis dígitos al azar, con ceros a la izquierda si hace falta."""
    return f"{secrets.randbelow(10**LARGO):0{LARGO}d}"


def huella(celular: str, codigo: str, secreto: bytes) -> str:
    return hmac.new(secreto, f"{celular}:{codigo}".encode(), hashlib.sha256).hexdigest()


def coincide(guardada: str, celular: str, codigo: str, secreto: bytes) -> bool:
    return hmac.compare_digest(guardada, huella(celular, codigo, secreto))


def vence_en(creado_en: datetime) -> datetime:
    return creado_en + timedelta(minutes=VIGENCIA_MIN)


def segundos_para_reenviar(ahora: datetime, envios_recientes: Iterable[datetime]) -> int:
    """Cuánto falta para poder enviar otro código a ese número. Cero si ya se puede.

    `envios_recientes` son las horas de los códigos enviados a ese número. Reglas:
    uno por minuto y cinco por hora.
    """
    en_la_ventana = sorted(e for e in envios_recientes if e > ahora - VENTANA_DE_ENVIOS)
    if not en_la_ventana:
        return 0

    disponible_en = en_la_ventana[-1] + timedelta(seconds=ESPERA_ENTRE_ENVIOS_S)
    if len(en_la_ventana) >= MAX_ENVIOS_POR_HORA:
        # Hay que esperar a que el más antiguo de los últimos cinco salga de la ventana.
        sale_de_la_ventana = en_la_ventana[-MAX_ENVIOS_POR_HORA] + VENTANA_DE_ENVIOS
        disponible_en = max(disponible_en, sale_de_la_ventana)

    falta = (disponible_en - ahora).total_seconds()
    return max(0, math.ceil(falta))
