"""Tablas de la subasta: ofertas de los técnicos y ampliaciones de presupuesto. Sin lógica."""

from django.db import models
from django.db.models import Q

from apps.comun.models import ModeloBase
from apps.comun.niveles import ETIQUETAS_DE_NIVEL, Nivel

from .dominio.estados import ACTIVAS, EstadoAmpliacion, EstadoOferta
from .dominio.reglas import LARGO_DEL_CONCEPTO


class Oferta(ModeloBase):
    """Lo que un técnico ofrece por una solicitud: su neto y en cuánto llega.

    `total_cliente` es lo que verá el cliente por ese neto. Se calcula al ofertar y no
    cambia más. `version_solicitud` dice sobre qué versión de la solicitud se ofertó.
    """

    solicitud = models.ForeignKey(
        "solicitudes.Solicitud", on_delete=models.PROTECT, related_name="ofertas"
    )
    tecnico = models.ForeignKey(
        "tecnicos.Tecnico", on_delete=models.PROTECT, related_name="ofertas"
    )
    version_solicitud = models.PositiveIntegerField()
    neto = models.BigIntegerField()
    total_cliente = models.BigIntegerField()
    # El nivel del técnico al ofertar: de él sale la comisión dentro de `total_cliente`.
    nivel = models.CharField(
        max_length=8, choices=[(n.value, ETIQUETAS_DE_NIVEL[n]) for n in Nivel]
    )
    llegada_min = models.PositiveIntegerField()
    mensaje = models.TextField(blank=True)
    estado = models.CharField(
        max_length=14,
        choices=[(e.value, e.value) for e in EstadoOferta],
        default=EstadoOferta.VIGENTE.value,
    )

    class Meta:
        db_table = "ofertas"
        ordering = ["creado_en"]
        constraints = [
            # Un técnico tiene a lo más una oferta activa por solicitud. Si mejora su
            # precio, la anterior pasa a `descartada` y entra la nueva.
            models.UniqueConstraint(
                fields=["solicitud", "tecnico"],
                condition=Q(estado__in=sorted(e.value for e in ACTIVAS)),
                name="una_oferta_activa_por_tecnico",
            ),
        ]

    def __str__(self) -> str:
        return f"oferta de {self.tecnico} ({self.estado})"


class Ampliacion(ModeloBase):
    """Aumento de presupuesto que el técnico pide en pleno trabajo. Lo aprueba el cliente."""

    solicitud = models.ForeignKey(
        "solicitudes.Solicitud", on_delete=models.PROTECT, related_name="ampliaciones"
    )
    concepto = models.CharField(max_length=LARGO_DEL_CONCEPTO)
    neto = models.BigIntegerField()
    estado = models.CharField(
        max_length=10,
        choices=[(e.value, e.value) for e in EstadoAmpliacion],
        default=EstadoAmpliacion.PENDIENTE.value,
    )

    class Meta:
        db_table = "ampliaciones"
        verbose_name = "ampliación"
        verbose_name_plural = "ampliaciones"
        ordering = ["creado_en"]
        constraints = [
            # El técnico espera la respuesta de una antes de pedir otra.
            models.UniqueConstraint(
                fields=["solicitud"],
                condition=Q(estado=EstadoAmpliacion.PENDIENTE.value),
                name="una_ampliacion_pendiente",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.concepto} ({self.estado})"
