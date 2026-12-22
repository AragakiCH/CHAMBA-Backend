from django.contrib import admin

from apps.comun.admin import SoloLectura

from .models import Parametro


@admin.register(Parametro)
class ParametroAdmin(SoloLectura):
    """Historial de parámetros. Se editan por la API (POST /precios/parametros), que
    valida cada valor y crea una versión nueva sin tocar las anteriores."""

    list_display = ("clave", "valor", "version", "vigente_desde", "editado_por")
    list_filter = ("clave",)
    ordering = ("-version", "clave")

    def has_delete_permission(self, request, obj=None):
        return False
