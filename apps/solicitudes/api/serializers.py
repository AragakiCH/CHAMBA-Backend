from rest_framework import serializers

from apps.solicitudes.models import Categoria


class CategoriaSalida(serializers.ModelSerializer):
    class Meta:
        model = Categoria
        fields = ["slug", "nombre", "asistente"]
        read_only_fields = fields
