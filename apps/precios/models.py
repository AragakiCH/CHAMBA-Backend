"""Tabla parametros: las tasas y topes del motor de precios, versionados."""

from django.conf import settings
from django.db import models

from apps.comun.models import ModeloBase


class Parametro(ModeloBase):
    """Un valor de un parámetro en una versión.

    Las filas no se editan ni se borran. Cada cambio crea una versión nueva con una fila
    por parámetro cambiado. El juego de valores de la versión N es, para cada clave, su
    fila de versión más alta que no pase de N.
    """

    # Qué claves existen y cómo se valida cada una lo dice dominio/claves.py.
    clave = models.CharField(max_length=40)
    valor = models.CharField(max_length=40)
    version = models.PositiveIntegerField()
    vigente_desde = models.DateTimeField()
    editado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        db_table = "parametros"
        verbose_name = "parámetro"
        verbose_name_plural = "parámetros"
        ordering = ["-version", "clave"]
        constraints = [
            models.UniqueConstraint(
                fields=["clave", "version"], name="parametro_unico_por_version"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.clave} = {self.valor} (v{self.version})"
