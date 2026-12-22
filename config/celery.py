"""Celery: el proceso `worker` ejecuta tareas en cola y `beat` dispara las programadas.

Los relojes del negocio (expirar solicitudes, autoconfirmar, etc.) se hacen por barrido:
beat consulta cada minuto qué venció. Las tareas llegan con cada etapa, en el `tasks.py`
de su app; aquí solo se configura.
"""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.local")

app = Celery("chamba")
# Toma de settings todo lo que empiece con CELERY_.
app.config_from_object("django.conf:settings", namespace="CELERY")
# Busca un tasks.py en cada app instalada.
app.autodiscover_tasks()
