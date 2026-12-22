"""Piezas compartidas para Django Admin, la consola inicial de Operaciones."""

from django.contrib import admin, messages

from apps.comun.errores import ErrorDeDominio


class SoloLectura(admin.ModelAdmin):
    """Para tablas que Operaciones consulta pero no debe editar a mano."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


def ejecutar_en_cada_uno(modeladmin, request, seleccion, servicio, hecho: str, **datos) -> None:
    """Llama a un servicio por cada fila elegida y cuenta al final qué pasó con cada una.

    Así una acción del Admin usa las mismas reglas que la API: si el dominio la rechaza,
    Operaciones ve el motivo en pantalla.
    """
    logrados = 0
    for objeto in seleccion:
        try:
            servicio(objeto.pk, por=request.user, **datos)
            logrados += 1
        except ErrorDeDominio as error:
            detalle = f" ({error.detalles})" if error.detalles else ""
            modeladmin.message_user(
                request, f"{objeto}: {error.mensaje}{detalle}", level=messages.ERROR
            )
    if logrados:
        modeladmin.message_user(request, f"{logrados} {hecho}.", level=messages.SUCCESS)
