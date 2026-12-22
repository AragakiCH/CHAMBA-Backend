"""Base de todas las tablas. `comun` no tiene tablas propias."""

import uuid

from django.db import models


class ModeloBase(models.Model):
    """Lo que toda tabla de CHAMBA trae: id UUID y las dos fechas de control."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
