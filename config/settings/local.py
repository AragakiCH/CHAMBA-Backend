"""Ajustes para desarrollar en tu máquina. Es el entorno por defecto de manage.py."""

from .base import *  # noqa: F403
from .base import OTP_SECRETO, SECRET_KEY, env

DEBUG = True
ALLOWED_HOSTS = ["*"]

# Clave solo para desarrollo. Producción exige la suya por variable de entorno.
SECRET_KEY = SECRET_KEY or "solo-para-desarrollo-no-usar-en-produccion"
OTP_SECRETO = OTP_SECRETO or "secreto-otp-solo-para-desarrollo"

# Sin credenciales de Meta, el código de ingreso se escribe en el registro del worker:
#   docker compose logs -f worker
# Para probar el envío real: CANAL_DE_CODIGOS=whatsapp y las variables WHATSAPP_*.
CANAL_DE_CODIGOS = env("CANAL_DE_CODIGOS", default="consola")

# Permite confirmar un servicio sin cobrarlo, para probar el recorrido completo.
PAGOS_SIMULADOS = True
