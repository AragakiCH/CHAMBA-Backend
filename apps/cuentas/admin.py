from django.contrib import admin

from apps.comun.admin import SoloLectura

from .models import CodigoOtp, Consentimiento, Direccion, Dispositivo, Usuario


@admin.register(Usuario)
class UsuarioAdmin(admin.ModelAdmin):
    """Vista de consulta para Operaciones. La contraseña se cambia con `changepassword`."""

    list_display = ("celular", "nombre", "rol", "distrito", "is_active", "creado_en")
    list_filter = ("rol", "is_active", "is_staff")
    search_fields = ("celular", "nombre", "documento", "email")
    ordering = ("-creado_en",)
    exclude = ("password",)
    readonly_fields = ("last_login", "creado_en", "actualizado_en", "culqi_cliente_id")
    filter_horizontal = ("groups", "user_permissions")


@admin.register(Direccion)
class DireccionAdmin(admin.ModelAdmin):
    list_display = ("direccion", "usuario", "creado_en")
    search_fields = ("direccion", "usuario__celular")
    raw_id_fields = ("usuario",)


@admin.register(Dispositivo)
class DispositivoAdmin(admin.ModelAdmin):
    list_display = ("usuario", "creado_en")
    search_fields = ("usuario__celular",)
    raw_id_fields = ("usuario",)


@admin.register(Consentimiento)
class ConsentimientoAdmin(SoloLectura):
    list_display = ("usuario", "tipo", "otorgado_en", "revocado_en")
    list_filter = ("tipo",)
    search_fields = ("usuario__celular",)


@admin.register(CodigoOtp)
class CodigoOtpAdmin(SoloLectura):
    """Sirve para ver si a alguien le llegó su código. El código en sí no se guarda."""

    list_display = ("celular", "canal", "creado_en", "expira_en", "intentos", "usado_en")
    list_filter = ("canal",)
    search_fields = ("celular",)
    exclude = ("codigo_hash",)
