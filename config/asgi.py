"""Entrada ASGI: el proceso `web` atiende HTTP y WebSocket desde aquí."""

import os

from channels.routing import ProtocolTypeRouter, URLRouter
from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.local")

# Debe crearse antes de importar código que use modelos.
aplicacion_http = get_asgi_application()

# Cada app agrega aquí las rutas de su consumers.py (etapa 4: grupo solicitud.{id}).
# La autenticación de los sockets por JWT llega con esa misma etapa.
rutas_websocket: list = []

application = ProtocolTypeRouter(
    {
        "http": aplicacion_http,
        "websocket": URLRouter(rutas_websocket),
    }
)
