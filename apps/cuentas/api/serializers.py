"""Forma del JSON que entra y sale. Sin reglas de negocio: esas están en dominio/ y services.py."""

from django.contrib.gis.geos import Point
from rest_framework import serializers

from apps.cuentas.dominio import perfil
from apps.cuentas.dominio.consentimientos import TipoDeConsentimiento
from apps.cuentas.models import Consentimiento, Direccion, Dispositivo, Usuario

TIPOS_DE_CONSENTIMIENTO = [tipo.value for tipo in TipoDeConsentimiento]


# ------------------------------------------------------------------ ingreso
class SolicitarOtpEntrada(serializers.Serializer):
    celular = serializers.CharField(max_length=20)


class VerificarOtpEntrada(serializers.Serializer):
    celular = serializers.CharField(max_length=20)
    codigo = serializers.CharField(max_length=12)


class MensajeSalida(serializers.Serializer):
    mensaje = serializers.CharField()


class RenovarSesionEntrada(serializers.Serializer):
    refresco = serializers.CharField()


class TokensSalida(serializers.Serializer):
    acceso = serializers.CharField()
    refresco = serializers.CharField()


class UsuarioSalida(serializers.ModelSerializer):
    perfil_completo = serializers.SerializerMethodField()

    class Meta:
        model = Usuario
        fields = [
            "id",
            "celular",
            "rol",
            "nombre",
            "documento",
            "email",
            "distrito",
            "verificado_en",
            "perfil_completo",
        ]
        read_only_fields = fields

    def get_perfil_completo(self, usuario: Usuario) -> bool:
        return perfil.perfil_completo(nombre=usuario.nombre, documento=usuario.documento)


class SesionSalida(serializers.Serializer):
    acceso = serializers.CharField(source="tokens.acceso")
    refresco = serializers.CharField(source="tokens.refresco")
    es_nuevo = serializers.BooleanField()
    usuario = UsuarioSalida()


# ------------------------------------------------------------------ perfil
class PerfilEntrada(serializers.Serializer):
    """Todos los campos son opcionales: solo se cambia lo que llega."""

    nombre = serializers.CharField(max_length=150, required=False)
    documento = serializers.CharField(max_length=20, required=False)
    email = serializers.EmailField(required=False, allow_blank=True)
    distrito = serializers.CharField(max_length=80, required=False, allow_blank=True)


# ------------------------------------------------------------------ direcciones
class DireccionSerializer(serializers.ModelSerializer):
    """La ubicación viaja como latitud y longitud; en la base es un punto de PostGIS."""

    latitud = serializers.FloatField(min_value=-90, max_value=90, source="ubicacion.y")
    longitud = serializers.FloatField(min_value=-180, max_value=180, source="ubicacion.x")

    class Meta:
        model = Direccion
        fields = ["id", "direccion", "latitud", "longitud", "creado_en"]
        read_only_fields = ["id", "creado_en"]

    def validate(self, datos: dict) -> dict:
        punto = datos.pop("ubicacion", None)
        if punto is not None:
            if set(punto) != {"x", "y"}:
                raise serializers.ValidationError({"latitud": "Envía latitud y longitud juntas."})
            datos["ubicacion"] = Point(punto["x"], punto["y"], srid=4326)
        return datos


# ------------------------------------------------------------------ dispositivos
class DispositivoEntrada(serializers.Serializer):
    token_push = serializers.CharField(max_length=512)


class DispositivoSalida(serializers.ModelSerializer):
    class Meta:
        model = Dispositivo
        fields = ["id", "token_push"]
        read_only_fields = fields


# ------------------------------------------------------------------ consentimientos
class ConsentimientoEntrada(serializers.Serializer):
    tipo = serializers.ChoiceField(choices=TIPOS_DE_CONSENTIMIENTO)


class ConsentimientoSalida(serializers.ModelSerializer):
    tipo = serializers.ChoiceField(choices=TIPOS_DE_CONSENTIMIENTO, read_only=True)

    class Meta:
        model = Consentimiento
        fields = ["id", "tipo", "otorgado_en"]
        read_only_fields = fields
