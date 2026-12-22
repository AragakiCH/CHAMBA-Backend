"""Forma del JSON que entra y sale. Sin reglas de negocio."""

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.comun.niveles import Nivel
from apps.tecnicos import selectors
from apps.tecnicos.dominio import examen
from apps.tecnicos.dominio.estados import EstadoTecnico
from apps.tecnicos.dominio.oficios import MAX_OFICIOS
from apps.tecnicos.dominio.requisitos import (
    FORMATOS_POR_DOCUMENTO,
    EstadoDeDocumento,
    TipoDeDocumento,
)
from apps.tecnicos.models import PortafolioFoto, Tecnico, TecnicoDocumento

NIVELES = [nivel.value for nivel in Nivel]
ESTADOS_DE_TECNICO = [estado.value for estado in EstadoTecnico]
ESTADOS_DE_DOCUMENTO = [estado.value for estado in EstadoDeDocumento]
TIPOS_DE_DOCUMENTO = [tipo.value for tipo in TipoDeDocumento]
DOCUMENTOS_QUE_SE_SUBEN = [tipo.value for tipo in FORMATOS_POR_DOCUMENTO]


def _oficios(tecnico: Tecnico) -> list[str]:
    """Los slugs de sus oficios; el primero es el principal."""
    return [elegido.categoria.slug for elegido in tecnico.oficios_elegidos.all()]


# ------------------------------------------------------------------ entradas del técnico
class RegistroDeTecnicoEntrada(serializers.Serializer):
    nombre = serializers.CharField(max_length=150)
    dni = serializers.CharField(max_length=12)
    distrito = serializers.CharField(max_length=80)
    oficios = serializers.ListField(
        child=serializers.SlugField(), min_length=1, max_length=MAX_OFICIOS
    )
    acepta_terminos = serializers.BooleanField()


class DatosDeTecnicoEntrada(serializers.Serializer):
    """Todos los campos son opcionales: solo se cambia lo que llega."""

    ruc10 = serializers.CharField(max_length=16, required=False)
    cuenta_banco = serializers.CharField(max_length=40, required=False, allow_blank=True)
    oficios = serializers.ListField(
        child=serializers.SlugField(), min_length=1, max_length=MAX_OFICIOS, required=False
    )


class ConexionEntrada(serializers.Serializer):
    en_linea = serializers.BooleanField()


class DocumentoDeTecnicoEntrada(serializers.Serializer):
    tipo = serializers.ChoiceField(choices=DOCUMENTOS_QUE_SE_SUBEN)
    archivo = serializers.FileField()


class ExamenEntrada(serializers.Serializer):
    respuestas = serializers.ListField(child=serializers.IntegerField(min_value=0))


class FotoDePortafolioEntrada(serializers.Serializer):
    archivo = serializers.FileField()


class VisibilidadDeFotoEntrada(serializers.Serializer):
    visible = serializers.BooleanField()


# ------------------------------------------------------------------ entradas de Operaciones
class NivelEntrada(serializers.Serializer):
    nivel = serializers.ChoiceField(choices=NIVELES)


class StrikeEntrada(serializers.Serializer):
    motivo = serializers.CharField(max_length=255)


class RevisionDeDocumentoEntrada(serializers.Serializer):
    aprobado = serializers.BooleanField()
    vence_en = serializers.DateField(required=False, allow_null=True)


# ------------------------------------------------------------------ salidas
class DocumentoDeTecnicoSalida(serializers.ModelSerializer):
    tipo = serializers.ChoiceField(choices=TIPOS_DE_DOCUMENTO, read_only=True)
    estado = serializers.ChoiceField(choices=ESTADOS_DE_DOCUMENTO, read_only=True)

    class Meta:
        model = TecnicoDocumento
        fields = ["id", "tipo", "estado", "vence_en"]
        read_only_fields = fields


class FotoDePortafolioSalida(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = PortafolioFoto
        fields = ["id", "url", "verificado", "visible"]
        read_only_fields = fields

    def get_url(self, foto: PortafolioFoto) -> str:
        peticion = self.context.get("request")
        return peticion.build_absolute_uri(foto.archivo.url) if peticion else foto.archivo.url


class TecnicoSalida(serializers.ModelSerializer):
    """Lo que ve el propio técnico de su cuenta."""

    nombre = serializers.CharField(source="usuario.nombre", read_only=True)
    celular = serializers.CharField(source="usuario.celular", read_only=True)
    distrito = serializers.CharField(source="usuario.distrito", read_only=True)
    nivel = serializers.ChoiceField(choices=NIVELES, read_only=True)
    estado = serializers.ChoiceField(choices=ESTADOS_DE_TECNICO, read_only=True)
    oficios = serializers.SerializerMethodField()
    documentos = DocumentoDeTecnicoSalida(many=True, read_only=True)
    strikes = serializers.SerializerMethodField()
    faltan = serializers.SerializerMethodField()

    class Meta:
        model = Tecnico
        fields = [
            "id",
            "nombre",
            "celular",
            "distrito",
            "estado",
            "nivel",
            "en_linea",
            "ruc10",
            "cuenta_banco",
            "oficios",
            "documentos",
            "strikes",
            "faltan",
        ]
        read_only_fields = fields

    def get_oficios(self, tecnico: Tecnico) -> list[str]:
        return _oficios(tecnico)

    def get_strikes(self, tecnico: Tecnico) -> int:
        return len(tecnico.strikes.all())

    def get_faltan(self, tecnico: Tecnico) -> list[str]:
        """Códigos de lo que le falta para ser aprobado. Vacío si ya está todo."""
        return selectors.faltantes(tecnico)


class TecnicoOpsSalida(TecnicoSalida):
    """Lo que ve Operaciones: suma el documento, las ventas y lo que falta revisar."""

    usuario_id = serializers.UUIDField(read_only=True)
    documento = serializers.CharField(source="usuario.documento", read_only=True)
    fotos = serializers.SerializerMethodField()

    class Meta(TecnicoSalida.Meta):
        fields = [*TecnicoSalida.Meta.fields, "usuario_id", "documento", "ventas_mes_base", "fotos"]
        read_only_fields = fields

    def get_fotos(self, tecnico: Tecnico) -> int:
        return len(tecnico.fotos.all())

    def get_faltan(self, tecnico: Tecnico) -> list[str]:
        return selectors.faltantes(tecnico, para_aprobar=True)


class PerfilPublicoSalida(serializers.ModelSerializer):
    """Lo que ve un cliente del técnico. Nada de documentos, RUC ni cuenta bancaria."""

    nombre = serializers.CharField(source="usuario.nombre", read_only=True)
    distrito = serializers.CharField(source="usuario.distrito", read_only=True)
    nivel = serializers.ChoiceField(choices=NIVELES, read_only=True)
    oficios = serializers.SerializerMethodField()
    fotos = serializers.SerializerMethodField()

    class Meta:
        model = Tecnico
        fields = ["id", "nombre", "distrito", "nivel", "oficios", "fotos"]
        read_only_fields = fields

    def get_oficios(self, tecnico: Tecnico) -> list[str]:
        return _oficios(tecnico)

    @extend_schema_field(FotoDePortafolioSalida(many=True))
    def get_fotos(self, tecnico: Tecnico) -> list[dict]:
        visibles = [foto for foto in tecnico.fotos.all() if foto.visible]
        return FotoDePortafolioSalida(visibles, many=True, context=self.context).data


class PreguntaDeExamenSalida(serializers.Serializer):
    texto = serializers.CharField()
    opciones = serializers.ListField(child=serializers.CharField())


def preguntas_del_examen() -> list[dict]:
    """Las preguntas sin la respuesta correcta."""
    return [{"texto": p.texto, "opciones": list(p.opciones)} for p in examen.PREGUNTAS]
