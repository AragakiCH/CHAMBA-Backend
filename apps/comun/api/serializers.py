from rest_framework import serializers

ESTADOS_DE_SALUD = ["ok", "degradado"]


class SaludSalida(serializers.Serializer):
    estado = serializers.ChoiceField(choices=ESTADOS_DE_SALUD)
    base_de_datos = serializers.BooleanField()
    version = serializers.CharField()


class ErrorSalida(serializers.Serializer):
    """Forma única de los errores de la API."""

    codigo = serializers.CharField()
    mensaje = serializers.CharField()
    detalles = serializers.JSONField(allow_null=True)
