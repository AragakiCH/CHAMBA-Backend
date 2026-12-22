"""Django Admin de técnicos: la consola de Operaciones mientras no exista la de Flutter.

Los datos no se editan a mano. Las acciones del menú llaman a los mismos servicios que
la API, así que aplican las mismas reglas y dejan el mismo rastro.
"""

from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html

from apps.comun.admin import SoloLectura, ejecutar_en_cada_uno
from apps.comun.niveles import Nivel

from . import services
from .dominio.requisitos import TipoDeDocumento
from .models import PortafolioFoto, Strike, Tecnico, TecnicoDocumento, TecnicoOficio


class OficiosEnLinea(admin.TabularInline):
    model = TecnicoOficio
    extra = 0
    can_delete = False
    readonly_fields = ("categoria",)

    def has_add_permission(self, request, obj=None):
        return False


class DocumentosEnLinea(admin.TabularInline):
    model = TecnicoDocumento
    extra = 0
    can_delete = False
    fields = ("tipo", "estado", "vence_en", "descargar")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description="archivo")
    def descargar(self, documento: TecnicoDocumento) -> str:
        return _enlace_de_descarga(documento)


@admin.register(Tecnico)
class TecnicoAdmin(SoloLectura):
    list_display = ("nombre", "celular", "estado", "nivel", "en_linea", "total_de_strikes")
    list_filter = ("estado", "nivel", "en_linea")
    search_fields = ("usuario__nombre", "usuario__celular", "usuario__documento", "ruc10")
    list_select_related = ("usuario",)
    inlines = (OficiosEnLinea, DocumentosEnLinea)
    actions = (
        "aprobar",
        "rechazar",
        "suspender",
        "reactivar",
        "pasar_a_base",
        "pasar_a_pro",
        "pasar_a_elite",
    )

    @admin.display(description="nombre", ordering="usuario__nombre")
    def nombre(self, tecnico: Tecnico) -> str:
        return tecnico.usuario.nombre

    @admin.display(description="celular")
    def celular(self, tecnico: Tecnico) -> str:
        return tecnico.usuario.celular

    @admin.display(description="strikes")
    def total_de_strikes(self, tecnico: Tecnico) -> int:
        return tecnico.strikes.count()

    @admin.action(description="Aprobar (nivel Base)")
    def aprobar(self, request, seleccion):
        ejecutar_en_cada_uno(self, request, seleccion, services.aprobar, "aprobados")

    @admin.action(description="Rechazar")
    def rechazar(self, request, seleccion):
        ejecutar_en_cada_uno(self, request, seleccion, services.rechazar, "rechazados")

    @admin.action(description="Suspender")
    def suspender(self, request, seleccion):
        ejecutar_en_cada_uno(self, request, seleccion, services.suspender, "suspendidos")

    @admin.action(description="Reactivar")
    def reactivar(self, request, seleccion):
        ejecutar_en_cada_uno(self, request, seleccion, services.reactivar, "reactivados")

    @admin.action(description="Cambiar nivel a Base")
    def pasar_a_base(self, request, seleccion):
        self._cambiar_nivel(request, seleccion, Nivel.BASE)

    @admin.action(description="Cambiar nivel a Pro")
    def pasar_a_pro(self, request, seleccion):
        self._cambiar_nivel(request, seleccion, Nivel.PRO)

    @admin.action(description="Cambiar nivel a Elite")
    def pasar_a_elite(self, request, seleccion):
        self._cambiar_nivel(request, seleccion, Nivel.ELITE)

    def _cambiar_nivel(self, request, seleccion, nivel: Nivel) -> None:
        ejecutar_en_cada_uno(
            self, request, seleccion, services.cambiar_nivel, f"pasaron a {nivel}", nivel=nivel
        )


@admin.register(TecnicoDocumento)
class TecnicoDocumentoAdmin(SoloLectura):
    """Los documentos que Operaciones revisa: DNI, selfie y antecedentes.

    El examen no aparece aquí porque lo califica el sistema; se ve en la ficha del técnico.
    """

    list_display = ("tecnico", "tipo", "estado", "vence_en", "descargar", "actualizado_en")
    list_filter = ("estado", "tipo")
    search_fields = ("tecnico__usuario__nombre", "tecnico__usuario__celular")
    list_select_related = ("tecnico__usuario",)
    actions = ("aprobar", "rechazar")
    exclude = ("archivo",)

    def get_queryset(self, request):
        return super().get_queryset(request).exclude(tipo=TipoDeDocumento.EXAMEN.value)

    @admin.display(description="archivo")
    def descargar(self, documento: TecnicoDocumento) -> str:
        return _enlace_de_descarga(documento)

    @admin.action(description="Aprobar documentos")
    def aprobar(self, request, seleccion):
        ejecutar_en_cada_uno(
            self, request, seleccion, services.revisar_documento, "aprobados", aprobado=True
        )

    @admin.action(description="Rechazar documentos: el técnico debe subirlos de nuevo")
    def rechazar(self, request, seleccion):
        ejecutar_en_cada_uno(
            self, request, seleccion, services.revisar_documento, "rechazados", aprobado=False
        )


@admin.register(PortafolioFoto)
class PortafolioFotoAdmin(SoloLectura):
    list_display = ("tecnico", "verificado", "visible", "creado_en")
    list_filter = ("verificado", "visible")
    list_select_related = ("tecnico__usuario",)


@admin.register(Strike)
class StrikeAdmin(SoloLectura):
    """Historial de strikes. Se aplican por la API: POST /tecnicos/{id}/strikes."""

    list_display = ("tecnico", "motivo", "aplicado_por", "creado_en")
    search_fields = ("tecnico__usuario__nombre", "motivo")
    list_select_related = ("tecnico__usuario", "aplicado_por")


def _enlace_de_descarga(documento: TecnicoDocumento) -> str:
    """El archivo es privado: el enlace pasa por el endpoint que comprueba quién lo pide."""
    if not documento.archivo:
        return "sin archivo"
    url = reverse("tecnicos-documento-archivo", kwargs={"documento_id": documento.pk})
    return format_html('<a href="{}" target="_blank">ver</a>', url)
