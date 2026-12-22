"""Forma del JSON que entra y sale. Los montos van en céntimos enteros."""

from rest_framework import serializers

from apps.comun.niveles import Nivel
from apps.precios.dominio import Modo

NIVELES = [nivel.value for nivel in Nivel]
MODOS = [modo.value for modo in Modo]


class CotizarEntrada(serializers.Serializer):
    neto = serializers.IntegerField(min_value=0, help_text="Lo que recibe el técnico, en céntimos.")
    modo = serializers.ChoiceField(choices=MODOS, default=Modo.B2C.value)
    nivel = serializers.ChoiceField(
        choices=NIVELES,
        required=False,
        help_text="Solo para Operaciones. Un técnico siempre cotiza con su propio nivel.",
    )


class CotizacionSalida(serializers.Serializer):
    neto = serializers.IntegerField()
    tarifa = serializers.IntegerField(help_text="Comisión de CHAMBA, sin IGV.")
    fiscal = serializers.IntegerField(help_text="Costo tributario; solo en modo psi.")
    igv = serializers.IntegerField()
    total = serializers.IntegerField(help_text="Lo que paga el cliente.")
    detraccion = serializers.IntegerField()
    markup = serializers.DecimalField(max_digits=5, decimal_places=4)
    nivel = serializers.ChoiceField(choices=NIVELES)
    modo = serializers.ChoiceField(choices=MODOS)
    parametros_version = serializers.IntegerField()


class ParametroSalida(serializers.Serializer):
    nombre = serializers.CharField()
    tipo = serializers.CharField()
    descripcion = serializers.CharField()
    valor = serializers.CharField()


class ParametrosSalida(serializers.Serializer):
    version = serializers.IntegerField()
    parametros = ParametroSalida(many=True)


class EditarParametrosEntrada(serializers.Serializer):
    cambios = serializers.DictField(
        child=serializers.CharField(max_length=40),
        allow_empty=False,
        help_text='Por ejemplo {"markup_pro": "0.12"}. Los montos van en céntimos.',
    )
    vigente_desde = serializers.DateTimeField(required=False, allow_null=True)
