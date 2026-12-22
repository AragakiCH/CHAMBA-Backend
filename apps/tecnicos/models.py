"""Tablas de técnicos: tecnicos, tecnico_oficios, tecnico_documentos, portafolio_fotos y strikes.

Aquí solo hay datos y restricciones. Las reglas viven en dominio/ y los casos de uso en
services.py.
"""

import uuid

from django.conf import settings
from django.db import models

from apps.comun.almacenes import almacen_privado, almacen_publico
from apps.comun.models import ModeloBase
from apps.comun.niveles import ETIQUETAS_DE_NIVEL, Nivel

from .dominio.estados import EstadoTecnico
from .dominio.requisitos import EstadoDeDocumento, TipoDeDocumento


def _extension(nombre: str) -> str:
    return nombre.rsplit(".", 1)[-1].lower()


def ruta_de_documento(documento: "TecnicoDocumento", nombre: str) -> str:
    """El nombre con que se guarda no viene del usuario: lleva el tipo y un identificador."""
    return (
        f"tecnicos/{documento.tecnico_id}/{documento.tipo}-{uuid.uuid4().hex}.{_extension(nombre)}"
    )


def ruta_de_foto(foto: "PortafolioFoto", nombre: str) -> str:
    return f"tecnicos/{foto.tecnico_id}/portafolio/{uuid.uuid4().hex}.{_extension(nombre)}"


class Tecnico(ModeloBase):
    """Perfil profesional de un usuario con rol `tecnico`. Extensión 1 a 1 de usuarios."""

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="tecnico"
    )
    nivel = models.CharField(
        max_length=8,
        choices=[(n.value, ETIQUETAS_DE_NIVEL[n]) for n in Nivel],
        default=Nivel.BASE.value,
    )
    estado = models.CharField(
        max_length=12,
        choices=[(e.value, e.value) for e in EstadoTecnico],
        default=EstadoTecnico.REVISION.value,
    )
    ruc10 = models.CharField("RUC 10", max_length=11, blank=True)
    # Solo la referencia al secreto en la bóveda. La clave SOL nunca se guarda aquí.
    sol_ref = models.CharField(max_length=128, blank=True)
    # Ventas del mes que el técnico traía antes de CHAMBA, en céntimos. Cuenta para el Nuevo RUS.
    ventas_mes_base = models.BigIntegerField(default=0)
    en_linea = models.BooleanField(default=False)
    cuenta_banco = models.CharField(max_length=40, blank=True)

    oficios = models.ManyToManyField(
        "solicitudes.Categoria", through="TecnicoOficio", related_name="tecnicos"
    )

    class Meta:
        db_table = "tecnicos"
        verbose_name = "técnico"
        verbose_name_plural = "técnicos"

    def __str__(self) -> str:
        return str(self.usuario)  # su nombre o, si no lo tiene, su celular


class TecnicoOficio(ModeloBase):
    """Un oficio que ejerce un técnico.

    En el documento la clave es compuesta (técnico, categoría). Aquí lleva además un id
    propio, que es lo que Django maneja mejor; la pareja sigue siendo única.
    """

    tecnico = models.ForeignKey(Tecnico, on_delete=models.CASCADE, related_name="oficios_elegidos")
    categoria = models.ForeignKey("solicitudes.Categoria", on_delete=models.PROTECT)

    class Meta:
        db_table = "tecnico_oficios"
        verbose_name = "oficio de técnico"
        verbose_name_plural = "oficios de técnicos"
        ordering = ["creado_en"]  # el primero que eligió es su oficio principal
        constraints = [
            models.UniqueConstraint(
                fields=["tecnico", "categoria"], name="oficio_unico_por_tecnico"
            ),
        ]


class TecnicoDocumento(ModeloBase):
    """Un documento del técnico: DNI, selfie, antecedentes o el resultado del examen.

    Hay uno por tipo. Si el técnico lo vuelve a subir, reemplaza al anterior.
    """

    tecnico = models.ForeignKey(Tecnico, on_delete=models.CASCADE, related_name="documentos")
    tipo = models.CharField(max_length=16, choices=[(t.value, t.value) for t in TipoDeDocumento])
    # La columna guarda la ubicación del archivo en el almacén privado, no una dirección
    # pública. El examen no tiene archivo.
    archivo = models.FileField(
        db_column="archivo_url",
        storage=almacen_privado,
        upload_to=ruta_de_documento,
        max_length=255,
        blank=True,
    )
    estado = models.CharField(
        max_length=12,
        choices=[(e.value, e.value) for e in EstadoDeDocumento],
        default=EstadoDeDocumento.PENDIENTE.value,
    )
    vence_en = models.DateField(null=True, blank=True)  # por ejemplo, el CUL

    class Meta:
        db_table = "tecnico_documentos"
        verbose_name = "documento de técnico"
        verbose_name_plural = "documentos de técnicos"
        constraints = [
            models.UniqueConstraint(fields=["tecnico", "tipo"], name="documento_unico_por_tipo"),
        ]

    def __str__(self) -> str:
        return f"{self.tipo} de {self.tecnico}"


class PortafolioFoto(ModeloBase):
    """Foto pública del técnico.

    `verificado` es True solo si la foto viene de un servicio confirmado en el que el
    cliente autorizó su uso. La columna solicitud_id llega en la etapa 4.
    """

    tecnico = models.ForeignKey(Tecnico, on_delete=models.CASCADE, related_name="fotos")
    archivo = models.FileField(
        db_column="archivo_url",
        storage=almacen_publico,
        upload_to=ruta_de_foto,
        max_length=255,
    )
    verificado = models.BooleanField(default=False)
    visible = models.BooleanField(default=True)

    class Meta:
        db_table = "portafolio_fotos"
        verbose_name = "foto de portafolio"
        verbose_name_plural = "fotos de portafolio"
        ordering = ["-creado_en"]


class Strike(ModeloBase):
    """Sanción por fuga: acordar un trabajo por fuera de la app. Tres suspenden la cuenta."""

    tecnico = models.ForeignKey(Tecnico, on_delete=models.CASCADE, related_name="strikes")
    motivo = models.CharField(max_length=255)
    aplicado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        db_table = "strikes"
        verbose_name = "strike"
        verbose_name_plural = "strikes"
        ordering = ["-creado_en"]
