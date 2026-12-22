"""Ajustes para pytest: sin Redis y con contraseñas rápidas de calcular."""

import atexit
import shutil
import tempfile
from pathlib import Path

from .base import *  # noqa: F403
from .base import almacenes_en

SECRET_KEY = "clave-solo-para-pruebas-de-al-menos-32-bytes"
ALLOWED_HOSTS = ["*"]

# Hash rápido: las pruebas no necesitan uno seguro.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Los sockets se quedan en memoria y las tareas corren en el mismo proceso.
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

OTP_SECRETO = "secreto-otp-de-pruebas"
CANAL_DE_CODIGOS = "memoria"  # los tests leen el código enviado desde una lista

# Los archivos que suben las pruebas van a una carpeta temporal que se borra al terminar.
MEDIA_ROOT = Path(tempfile.mkdtemp(prefix="chamba-pruebas-"))
STORAGES = almacenes_en(MEDIA_ROOT)
atexit.register(shutil.rmtree, MEDIA_ROOT, ignore_errors=True)

# Permite confirmar un servicio sin cobrarlo, para probar el recorrido completo.
PAGOS_SIMULADOS = True
