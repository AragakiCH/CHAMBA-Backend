"""Canal de desarrollo: no envía nada, escribe el código en el registro del proceso.

Con Docker, el código aparece en `docker compose logs -f worker`.
Solo para desarrollo: en producción el código nunca debe quedar en un registro.
"""

import logging

from .base import Envio

registro = logging.getLogger(__name__)


class CanalConsola:
    def enviar_codigo(self, *, celular: str, codigo: str) -> Envio:
        registro.warning("CÓDIGO DE INGRESO para %s: %s (canal de desarrollo)", celular, codigo)
        return Envio(canal="whatsapp", id_mensaje="")
