"""Entradas y salidas de la API de solicitudes. Sin lógica: solo forma y validación básica.

Hay tres salidas para la misma solicitud, una por quién la mira:

- SolicitudSalida: el cliente dueño. Es la única que trae el código de llegada.
- SolicitudEnRadarSalida: un técnico antes del match. Sin dirección ni teléfono.
- TrabajoSalida: el técnico asignado. Con dirección y teléfono, sin el código.
"""

from django.urls import reverse
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.comun.niveles import Nivel
from apps.comun.roles import Rol
from apps.ofertas.selectors import ESTADOS_DE_AMPLIACION, ESTADOS_DE_OFERTA
from apps.solicitudes import selectors
from apps.solicitudes.dominio.estados import Accion, Estado, acciones_disponibles
from apps.solicitudes.dominio.fotos import MOMENTOS_DEL_TECNICO, Momento
from apps.solicitudes.dominio.reglas import LARGO_DE_LA_VENTANA, LARGO_DEL_DETALLE

# Listas con nombre propio: así el contrato OpenAPI llama igual a cada enumeración.
ESTADOS_DE_SOLICITUD = [estado.value for estado in Estado]
ACCIONES_DE_SOLICITUD = [accion.value for accion in Accion]
MOMENTOS_DE_FOTO = [momento.value for momento in Momento]
FOTOS_DEL_TECNICO = [momento.value for momento in MOMENTOS_DEL_TECNICO]
NIVELES = [nivel.value for nivel in Nivel]


# ------------------------------------------------------------------ catálogo
class CategoriaSalida(serializers.Serializer):
    slug = serializers.CharField()
    nombre = serializers.CharField()
    asistente = serializers.CharField()


# ------------------------------------------------------------------ entradas
class SolicitudEntrada(serializers.Serializer):
    """Datos para pedir un servicio. Las fotos son opcionales y viajan en el mismo envío."""

    categoria = serializers.SlugField(help_text="Slug del oficio, como en GET /categorias.")
    detalle = serializers.CharField(max_length=LARGO_DEL_DETALLE)
    direccion_id = serializers.UUIDField(help_text="Una de tus direcciones guardadas.")
    ventana = serializers.CharField(
        max_length=LARGO_DE_LA_VENTANA,
        required=False,
        allow_blank=True,
        help_text='Para cuándo. Si no se envía, es "lo antes posible".',
    )
    distrito = serializers.CharField(
        max_length=80,
        required=False,
        allow_blank=True,
        help_text="Distrito del servicio. Si no se envía, se usa el de tu perfil.",
    )
    consent_fotos = serializers.BooleanField(
        default=False, help_text="Permites que las fotos del cierre pasen al perfil del técnico."
    )
    fotos = serializers.ListField(child=serializers.FileField(), required=False, default=list)


class ActualizarSolicitudEntrada(serializers.Serializer):
    """Solo se envía lo que cambia. Con cualquier cambio sube la versión."""

    detalle = serializers.CharField(max_length=LARGO_DEL_DETALLE, required=False)
    ventana = serializers.CharField(max_length=LARGO_DE_LA_VENTANA, required=False)
    aclaracion = serializers.CharField(
        max_length=500,
        required=False,
        allow_blank=True,
        help_text="Un mensaje para todos los técnicos que están cotizando.",
    )
    fotos = serializers.ListField(child=serializers.FileField(), required=False, default=list)


class CancelarEntrada(serializers.Serializer):
    motivo = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class LlegadaEntrada(serializers.Serializer):
    """Dónde está el técnico cuando marca que llegó."""

    latitud = serializers.FloatField(min_value=-90, max_value=90)
    longitud = serializers.FloatField(min_value=-180, max_value=180)


class CodigoDeLlegadaEntrada(serializers.Serializer):
    codigo = serializers.CharField(max_length=12, help_text="Los 4 dígitos que dicta el cliente.")


class FotoDeTrabajoEntrada(serializers.Serializer):
    momento = serializers.ChoiceField(choices=FOTOS_DEL_TECNICO)
    archivo = serializers.FileField()


# ------------------------------------------------------------------ piezas de las salidas
class FotoDeSolicitudSalida(serializers.Serializer):
    id = serializers.UUIDField()
    momento = serializers.ChoiceField(choices=MOMENTOS_DE_FOTO)
    url = serializers.SerializerMethodField(
        help_text="Descarga privada: pide la misma sesión que el resto de la API."
    )

    def get_url(self, foto) -> str:
        ruta = reverse("solicitudes-foto-archivo", kwargs={"foto_id": foto.id})
        return self.context["request"].build_absolute_uri(ruta)


class TotalSalida(serializers.Serializer):
    """El precio final en céntimos, con las ampliaciones aprobadas ya sumadas."""

    neto = serializers.IntegerField(help_text="Lo que recibe el técnico.")
    ampliaciones_neto = serializers.IntegerField()
    tarifa = serializers.IntegerField(help_text="Comisión de CHAMBA, sin IGV.")
    fiscal = serializers.IntegerField(help_text="Costo tributario; solo en modo PSI.")
    igv = serializers.IntegerField()
    total = serializers.IntegerField(help_text="Lo que paga el cliente.")


class AmpliacionDeSolicitudSalida(serializers.Serializer):
    id = serializers.UUIDField()
    concepto = serializers.CharField()
    neto = serializers.IntegerField()
    total_cliente = serializers.IntegerField(help_text="Lo que esta ampliación le suma al cliente.")
    estado = serializers.ChoiceField(choices=ESTADOS_DE_AMPLIACION)


class TecnicoAsignadoSalida(serializers.Serializer):
    """El técnico que atiende. Su celular se ve recién después del match."""

    id = serializers.UUIDField()
    nombre = serializers.CharField(source="usuario.nombre")
    celular = serializers.CharField(source="usuario.celular")
    nivel = serializers.ChoiceField(choices=NIVELES)


class ClienteDelTrabajoSalida(serializers.Serializer):
    nombre = serializers.CharField()
    celular = serializers.CharField()


class _SolicitudBase(serializers.Serializer):
    """Lo que ven todos: qué se pide, para cuándo y en qué va."""

    id = serializers.UUIDField()
    categoria = serializers.CharField(source="categoria.slug")
    estado = serializers.ChoiceField(choices=ESTADOS_DE_SOLICITUD)
    version = serializers.IntegerField()
    detalle = serializers.SerializerMethodField()
    aclaraciones = serializers.SerializerMethodField()
    ventana = serializers.CharField()
    distrito = serializers.CharField()
    ofertas_en_subasta = serializers.IntegerField()
    creado_en = serializers.DateTimeField()

    def get_detalle(self, solicitud) -> str:
        return selectors.version_actual(solicitud).detalle

    def get_aclaraciones(self, solicitud) -> list[str]:
        return selectors.aclaraciones(solicitud)

    def _fotos(self, solicitud, *, momento: str | None = None) -> list[dict]:
        fotos = selectors.fotos_de(solicitud, momento=momento)
        return FotoDeSolicitudSalida(fotos, many=True, context=self.context).data

    def _total(self, solicitud) -> dict | None:
        if solicitud.total is None:
            return None
        cotizacion = solicitud.total.cotizacion
        return TotalSalida(
            {
                "neto": cotizacion.neto,
                "ampliaciones_neto": solicitud.total.ampliaciones_neto,
                "tarifa": cotizacion.tarifa,
                "fiscal": cotizacion.fiscal,
                "igv": cotizacion.igv,
                "total": cotizacion.total,
            }
        ).data

    def _acciones(self, solicitud, rol: Rol) -> list[str]:
        return sorted(
            accion.value for accion in acciones_disponibles(Estado(solicitud.estado), rol)
        )


# ------------------------------------------------------------------ salidas
class SolicitudSalida(_SolicitudBase):
    """La solicitud como la ve su cliente."""

    direccion = serializers.CharField()
    latitud = serializers.FloatField(source="ubicacion.y")
    longitud = serializers.FloatField(source="ubicacion.x")
    consent_fotos = serializers.BooleanField()
    fotos = serializers.SerializerMethodField()
    tecnico = TecnicoAsignadoSalida(allow_null=True)
    codigo = serializers.CharField(
        help_text="Código de llegada. Vacío hasta que eliges una oferta. Solo lo ve el cliente."
    )
    total = serializers.SerializerMethodField()
    ampliaciones = AmpliacionDeSolicitudSalida(many=True, source="ampliaciones.all")
    acciones = serializers.SerializerMethodField(
        help_text="Lo que el cliente puede hacer ahora, según el estado."
    )

    @extend_schema_field(FotoDeSolicitudSalida(many=True))
    def get_fotos(self, solicitud):
        return self._fotos(solicitud)

    @extend_schema_field(TotalSalida(allow_null=True))
    def get_total(self, solicitud):
        return self._total(solicitud)

    @extend_schema_field(
        serializers.ListField(child=serializers.ChoiceField(ACCIONES_DE_SOLICITUD))
    )
    def get_acciones(self, solicitud):
        return self._acciones(solicitud, Rol.CLIENTE)


class OfertaEnRadarSalida(serializers.Serializer):
    """La oferta con la que el técnico ya participa en esa solicitud."""

    id = serializers.UUIDField()
    estado = serializers.ChoiceField(choices=ESTADOS_DE_OFERTA)
    neto = serializers.IntegerField()
    total_cliente = serializers.IntegerField()
    llegada_min = serializers.IntegerField()


class SolicitudEnRadarSalida(_SolicitudBase):
    """La solicitud como la ve un técnico que puede cotizarla: sin dirección ni teléfono.

    La vista pasa en el contexto `mis_ofertas`: {id de la solicitud: oferta del técnico}.
    """

    cliente = serializers.SerializerMethodField(help_text="Solo el primer nombre.")
    fotos = serializers.SerializerMethodField(help_text="Solo las fotos del problema.")
    mi_oferta = serializers.SerializerMethodField(
        help_text="Tu oferta en esta solicitud, si ya enviaste una."
    )

    def get_cliente(self, solicitud) -> str:
        return (solicitud.cliente.nombre.split() or [""])[0]

    @extend_schema_field(OfertaEnRadarSalida(allow_null=True))
    def get_mi_oferta(self, solicitud):
        oferta = self.context["mis_ofertas"].get(solicitud.id)
        return OfertaEnRadarSalida(oferta).data if oferta else None

    @extend_schema_field(FotoDeSolicitudSalida(many=True))
    def get_fotos(self, solicitud):
        return self._fotos(solicitud, momento=Momento.PROBLEMA.value)


class TrabajoSalida(_SolicitudBase):
    """La solicitud como la ve el técnico asignado. Nunca trae el código de llegada."""

    direccion = serializers.CharField()
    latitud = serializers.FloatField(source="ubicacion.y")
    longitud = serializers.FloatField(source="ubicacion.x")
    cliente = ClienteDelTrabajoSalida()
    fotos = serializers.SerializerMethodField()
    neto = serializers.IntegerField(help_text="Lo acordado en la oferta, sin ampliaciones.")
    total = serializers.SerializerMethodField()
    ampliaciones = AmpliacionDeSolicitudSalida(many=True, source="ampliaciones.all")
    acciones = serializers.SerializerMethodField(
        help_text="Lo que el técnico puede hacer ahora, según el estado."
    )

    @extend_schema_field(FotoDeSolicitudSalida(many=True))
    def get_fotos(self, solicitud):
        return self._fotos(solicitud)

    @extend_schema_field(TotalSalida(allow_null=True))
    def get_total(self, solicitud):
        return self._total(solicitud)

    @extend_schema_field(
        serializers.ListField(child=serializers.ChoiceField(ACCIONES_DE_SOLICITUD))
    )
    def get_acciones(self, solicitud):
        return self._acciones(solicitud, Rol.TECNICO)


class EstadoDeSolicitudSalida(serializers.Serializer):
    """Respuesta corta de las acciones que comparten varios roles."""

    id = serializers.UUIDField()
    estado = serializers.ChoiceField(choices=ESTADOS_DE_SOLICITUD)
