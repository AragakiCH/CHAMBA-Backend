"""Entradas y salidas de la API de ofertas y ampliaciones. Sin lógica."""

from rest_framework import serializers

from apps.comun.niveles import Nivel
from apps.ofertas.dominio.estados import EstadoAmpliacion, EstadoOferta
from apps.ofertas.dominio.reglas import LARGO_DEL_CONCEPTO, LARGO_DEL_MENSAJE

ESTADOS_DE_OFERTA = [estado.value for estado in EstadoOferta]
ESTADOS_DE_AMPLIACION = [estado.value for estado in EstadoAmpliacion]
NIVELES = [nivel.value for nivel in Nivel]


# ------------------------------------------------------------------ entradas
class OfertaEntrada(serializers.Serializer):
    neto = serializers.IntegerField(help_text="Lo que quieres recibir, en céntimos.")
    llegada_min = serializers.IntegerField(help_text="En cuántos minutos llegas.")
    mensaje = serializers.CharField(
        max_length=LARGO_DEL_MENSAJE, required=False, allow_blank=True, default=""
    )


class AmpliacionEntrada(serializers.Serializer):
    concepto = serializers.CharField(max_length=LARGO_DEL_CONCEPTO, help_text="Qué encontraste.")
    neto = serializers.IntegerField(help_text="Cuánto más quieres recibir, en céntimos.")


class RespuestaDeAmpliacionEntrada(serializers.Serializer):
    aprobada = serializers.BooleanField()


# ------------------------------------------------------------------ salidas
class MiOfertaSalida(serializers.Serializer):
    """Una oferta como la ve el técnico que la envió."""

    id = serializers.UUIDField()
    solicitud_id = serializers.UUIDField()
    estado = serializers.ChoiceField(choices=ESTADOS_DE_OFERTA)
    version_solicitud = serializers.IntegerField(
        help_text="Sobre qué versión de la solicitud se hizo o se confirmó."
    )
    neto = serializers.IntegerField(help_text="Lo que recibes tú.")
    total_cliente = serializers.IntegerField(help_text="Lo que ve el cliente.")
    llegada_min = serializers.IntegerField()
    mensaje = serializers.CharField()
    creado_en = serializers.DateTimeField()


class TecnicoDeLaOfertaSalida(serializers.Serializer):
    """Quién ofrece. Su perfil completo está en GET /tecnicos/{id}/perfil."""

    id = serializers.UUIDField()
    nombre = serializers.CharField(source="usuario.nombre")
    nivel = serializers.ChoiceField(choices=NIVELES)


class OfertaSalida(serializers.Serializer):
    """Una oferta como la ve el cliente: el total que pagaría, no el neto del técnico."""

    id = serializers.UUIDField()
    estado = serializers.ChoiceField(choices=ESTADOS_DE_OFERTA)
    tecnico = TecnicoDeLaOfertaSalida()
    total_cliente = serializers.IntegerField(help_text="Lo que pagarías, en céntimos.")
    llegada_min = serializers.IntegerField()
    mensaje = serializers.CharField()
    creado_en = serializers.DateTimeField()


class AmpliacionSalida(serializers.Serializer):
    id = serializers.UUIDField()
    solicitud_id = serializers.UUIDField()
    concepto = serializers.CharField()
    neto = serializers.IntegerField()
    estado = serializers.ChoiceField(choices=ESTADOS_DE_AMPLIACION)
    creado_en = serializers.DateTimeField()
