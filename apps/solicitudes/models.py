"""Tablas de solicitudes. Por ahora solo el catálogo de oficios; el resto llega en la etapa 4."""

from django.db import models

from apps.comun.models import ModeloBase


class Categoria(ModeloBase):
    """Un oficio que se puede pedir: gasfitería, electricidad, cerrajería...

    Cada categoría tiene un asistente, que es la cara y la voz de la app para ese oficio.
    """

    slug = models.SlugField(max_length=40, unique=True)
    nombre = models.CharField(max_length=60)
    asistente = models.CharField(max_length=40)

    class Meta:
        db_table = "categorias"
        verbose_name = "categoría"
        verbose_name_plural = "categorías"
        ordering = ["nombre"]

    def __str__(self) -> str:
        return self.nombre
