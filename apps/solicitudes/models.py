"""Tablas de solicitudes: el catálogo de oficios, el pedido, sus versiones, fotos y eventos.

Aquí no hay lógica: los estados y las guardas están en dominio/ y los casos de uso en
services.py. Ninguna de estas filas se borra; una solicitud se cancela o expira.
"""

import uuid

from django.conf import settings
from django.contrib.gis.db import models as gis
from django.db import models

from apps.comun.almacenes import almacen_privado
from apps.comun.models import ModeloBase
from apps.comun.modos import ETIQUETAS_DE_MODO, Modo
from apps.comun.niveles import ETIQUETAS_DE_NIVEL, Nivel

from .dominio.estados import Estado
from .dominio.fotos import Momento
from .dominio.reglas import LARGO_DEL_CODIGO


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


class Solicitud(ModeloBase):
    """El pedido de un cliente y su estado.

    El detalle del problema no está aquí sino en `solicitud_versiones`: cada vez que el
    cliente actualiza la solicitud se guarda una versión nueva y `version` sube en uno.
    """

    cliente = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="solicitudes"
    )
    categoria = models.ForeignKey(Categoria, on_delete=models.PROTECT, related_name="solicitudes")
    # Vacío hasta que el cliente elige una oferta (estado `asignada`).
    tecnico = models.ForeignKey(
        "tecnicos.Tecnico",
        on_delete=models.PROTECT,
        related_name="solicitudes",
        null=True,
        blank=True,
    )
    modo = models.CharField(
        max_length=4,
        choices=[(m.value, ETIQUETAS_DE_MODO[m]) for m in Modo],
        default=Modo.B2C.value,
    )
    estado = models.CharField(
        max_length=12,
        choices=[(e.value, e.value) for e in Estado],
        default=Estado.PUBLICADA.value,
        db_index=True,
    )
    version = models.PositiveIntegerField(default=1)
    # Para cuándo lo quiere el cliente: "lo antes posible", "jue 15 · Mañana (8-12)".
    ventana = models.CharField(max_length=80)

    # Dónde es el servicio. Se copia de la dirección elegida: si el cliente la edita o la
    # borra después, la solicitud conserva el lugar donde se hizo el trabajo.
    direccion = models.CharField(max_length=255)
    distrito = models.CharField(max_length=80)
    ubicacion = gis.PointField(geography=True)

    # Lo que recibe el técnico, en céntimos. Se fija al elegir la oferta.
    neto = models.BigIntegerField(null=True, blank=True)
    # El nivel con que el técnico cotizó. Se guarda para que el total no cambie si
    # Operaciones lo sube o baja de nivel a mitad del servicio.
    nivel_tecnico = models.CharField(
        max_length=8, choices=[(n.value, ETIQUETAS_DE_NIVEL[n]) for n in Nivel], blank=True
    )
    precio_fijo = models.BooleanField(default=False)
    # Con qué versión de `parametros` se cotiza todo en esta solicitud.
    parametros_version = models.PositiveIntegerField()

    # Código de llegada: 4 dígitos que el cliente dicta en la puerta. Se guarda legible
    # porque el cliente tiene que volver a verlo. Con 5 intentos fallidos se bloquea.
    codigo = models.CharField(max_length=LARGO_DEL_CODIGO, blank=True)
    codigo_intentos = models.PositiveSmallIntegerField(default=0)

    # El cliente permite que las fotos del cierre pasen al portafolio del técnico.
    consent_fotos = models.BooleanField(default=False)
    # Aporte por consumo del cliente a su fondo de pensiones. Se calcula al emitir las boletas.
    aporte_pension = models.BigIntegerField(default=0)

    class Meta:
        db_table = "solicitudes"
        verbose_name_plural = "solicitudes"
        ordering = ["-creado_en"]
        indexes = [
            models.Index(fields=["cliente", "-creado_en"], name="solicitudes_de_cliente"),
            models.Index(fields=["tecnico", "estado"], name="solicitudes_de_tecnico"),
            models.Index(fields=["estado", "categoria"], name="solicitudes_en_el_radar"),
        ]

    def __str__(self) -> str:
        return f"{self.categoria} en {self.distrito} ({self.estado})"


class SolicitudVersion(ModeloBase):
    """Lo que el cliente pidió en cada versión. La 1 es la publicación original."""

    solicitud = models.ForeignKey(Solicitud, on_delete=models.PROTECT, related_name="versiones")
    version = models.PositiveIntegerField()
    detalle = models.TextField()
    ventana = models.CharField(max_length=80)
    # Un mensaje del cliente para todos los técnicos, al actualizar.
    aclaracion = models.TextField(blank=True)

    class Meta:
        db_table = "solicitud_versiones"
        verbose_name = "versión de solicitud"
        verbose_name_plural = "versiones de solicitud"
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(fields=["solicitud", "version"], name="version_unica"),
        ]

    def __str__(self) -> str:
        return f"v{self.version} de {self.solicitud_id}"


def ruta_de_foto(foto: "SolicitudFoto", nombre: str) -> str:
    """El nombre con que se guarda no viene del usuario: lleva el momento y un identificador."""
    extension = nombre.rsplit(".", 1)[-1].lower()
    return f"solicitudes/{foto.solicitud_id}/{foto.momento}-{uuid.uuid4().hex}.{extension}"


class SolicitudFoto(ModeloBase):
    """Foto del problema, del antes o del después. Son privadas: muestran la casa del cliente."""

    solicitud = models.ForeignKey(Solicitud, on_delete=models.PROTECT, related_name="fotos")
    momento = models.CharField(max_length=8, choices=[(m.value, m.value) for m in Momento])
    archivo = models.FileField(
        db_column="archivo_url", storage=almacen_privado, upload_to=ruta_de_foto, max_length=200
    )

    class Meta:
        db_table = "solicitud_fotos"
        verbose_name = "foto de solicitud"
        verbose_name_plural = "fotos de solicitud"
        ordering = ["creado_en"]

    def __str__(self) -> str:
        return f"{self.momento} de {self.solicitud_id}"


class SolicitudEvento(models.Model):
    """Cada cambio de estado, con quién lo hizo y cuándo. Solo se insertan: son el historial.

    `actor` vacío significa que lo hizo el sistema (un reloj). En `metadata` va lo propio
    de cada evento; el de llegada guarda el punto GPS donde el técnico marcó que llegó.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    solicitud = models.ForeignKey(Solicitud, on_delete=models.PROTECT, related_name="eventos")
    # Vacío en el primer evento, cuando la solicitud nace.
    de_estado = models.CharField(max_length=12, blank=True)
    a_estado = models.CharField(max_length=12)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
    )
    metadata = models.JSONField(default=dict, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "solicitud_eventos"
        verbose_name = "evento de solicitud"
        verbose_name_plural = "eventos de solicitud"
        ordering = ["creado_en"]
        indexes = [
            models.Index(fields=["solicitud", "creado_en"], name="eventos_de_solicitud"),
        ]

    def __str__(self) -> str:
        return f"{self.de_estado or 'nueva'} -> {self.a_estado}"
