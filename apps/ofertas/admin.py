"""Django Admin de ofertas y ampliaciones. Solo consulta: cambian por la API."""

from django.contrib import admin

from apps.comun.admin import SoloLectura

from .models import Ampliacion, Oferta


@admin.register(Oferta)
class OfertaAdmin(SoloLectura):
    list_display = ("solicitud", "tecnico", "neto", "total_cliente", "estado", "creado_en")
    list_filter = ("estado",)
    search_fields = ("tecnico__usuario__nombre", "tecnico__usuario__celular")
    list_select_related = ("solicitud__categoria", "tecnico__usuario")


@admin.register(Ampliacion)
class AmpliacionAdmin(SoloLectura):
    list_display = ("solicitud", "concepto", "neto", "estado", "creado_en")
    list_filter = ("estado",)
    list_select_related = ("solicitud__categoria",)
