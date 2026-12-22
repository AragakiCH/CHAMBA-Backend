"""Django Admin de solicitudes: lo que Operaciones consulta mientras no exista su consola.

Las solicitudes no se editan a mano. La única acción es cancelar, y llama al mismo
servicio que la API. El código de llegada no se muestra: solo lo ve el cliente.
"""

from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html

from apps.comun.admin import SoloLectura, ejecutar_en_cada_uno

from . import services
from .models import Categoria, Solicitud, SolicitudEvento, SolicitudFoto, SolicitudVersion


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "slug", "asistente")
    search_fields = ("nombre", "slug")


class _EnLinea(admin.TabularInline):
    """Filas que cuelgan de una solicitud, solo para leer."""

    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


class VersionesEnLinea(_EnLinea):
    model = SolicitudVersion
    fields = ("version", "detalle", "ventana", "aclaracion", "creado_en")
    readonly_fields = fields


class EventosEnLinea(_EnLinea):
    model = SolicitudEvento
    fields = ("creado_en", "de_estado", "a_estado", "actor", "metadata")
    readonly_fields = fields


class FotosEnLinea(_EnLinea):
    model = SolicitudFoto
    fields = ("momento", "ver", "creado_en")
    readonly_fields = fields

    @admin.display(description="archivo")
    def ver(self, foto: SolicitudFoto) -> str:
        # La foto es privada: el enlace pasa por el endpoint que comprueba quién la pide.
        url = reverse("solicitudes-foto-archivo", kwargs={"foto_id": foto.pk})
        return format_html('<a href="{}" target="_blank">ver</a>', url)


@admin.register(Solicitud)
class SolicitudAdmin(SoloLectura):
    list_display = ("categoria", "distrito", "estado", "cliente", "tecnico", "neto", "creado_en")
    list_filter = ("estado", "categoria", "modo")
    search_fields = ("cliente__nombre", "cliente__celular", "distrito", "direccion")
    list_select_related = ("categoria", "cliente", "tecnico__usuario")
    exclude = ("codigo",)
    inlines = (VersionesEnLinea, FotosEnLinea, EventosEnLinea)
    actions = ("cancelar",)

    @admin.action(description="Cancelar (Operaciones)")
    def cancelar(self, request, seleccion):
        ejecutar_en_cada_uno(
            self,
            request,
            seleccion,
            services.cancelar,
            "canceladas",
            motivo="Cancelada por Operaciones desde el Admin",
        )
