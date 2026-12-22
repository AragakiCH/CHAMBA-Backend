"""Tablas de cuentas: usuarios, direcciones, consentimientos, dispositivos y codigos_otp.

Aquí solo hay datos y restricciones. La lógica vive en dominio/ (reglas puras) y en
services.py (casos de uso).
"""

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.contrib.gis.db import models as gis
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.comun.models import ModeloBase
from apps.comun.roles import ETIQUETAS_DE_ROL, Rol

from .dominio import celular as dominio_celular
from .dominio.consentimientos import ETIQUETAS_DE_CONSENTIMIENTO, TipoDeConsentimiento
from .dominio.errores import CelularInvalido
from .dominio.otp import Canal


def validar_celular(valor: str) -> None:
    """Validador del campo: traduce el error del dominio al de los formularios de Django."""
    try:
        dominio_celular.normalizar(valor)
    except CelularInvalido as error:
        raise ValidationError(error.mensaje) from error


class GestorDeUsuarios(BaseUserManager):
    """Crea y busca usuarios por su celular, siempre en formato +51987654321."""

    use_in_migrations = True

    def create_user(self, celular: str, password: str | None = None, **campos):
        if not celular:
            raise ValueError("El celular es obligatorio.")
        usuario = self.model(celular=dominio_celular.normalizar(celular), **campos)
        # Quien entra por OTP no tiene contraseña. Solo Operaciones la usa, en Django Admin.
        if password:
            usuario.set_password(password)
        else:
            usuario.set_unusable_password()
        usuario.save(using=self._db)
        return usuario

    def create_superuser(self, celular: str, password: str | None = None, **campos):
        """Lo usa `manage.py createsuperuser`: una cuenta de Operaciones con acceso al Admin."""
        if not password:
            raise ValueError("La cuenta de administración necesita contraseña.")
        campos.setdefault("rol", Rol.OPS)
        campos["is_staff"] = True
        campos["is_superuser"] = True
        return self.create_user(celular, password, **campos)

    def get_by_natural_key(self, celular: str):
        """Lo usa el ingreso de Django Admin: acepta el celular escrito de cualquier forma."""
        if dominio_celular.es_valido(celular):
            celular = dominio_celular.normalizar(celular)
        return super().get_by_natural_key(celular)


class Usuario(ModeloBase, AbstractBaseUser, PermissionsMixin):
    """Toda persona que entra a CHAMBA: cliente, técnico, administrador B2B u Operaciones.

    `is_active`, `is_staff` y `is_superuser` conservan su nombre en inglés porque
    Django Admin los busca así.
    """

    celular = models.CharField(max_length=20, unique=True, validators=[validar_celular])
    email = models.EmailField(blank=True)  # Culqi lo exige para cobrar (etapa 5)
    culqi_cliente_id = models.CharField(max_length=64, blank=True)
    rol = models.CharField(
        max_length=16,
        choices=[(rol.value, ETIQUETAS_DE_ROL[rol]) for rol in Rol],
        default=Rol.CLIENTE.value,
    )
    documento = models.CharField("DNI o RUC", max_length=11, blank=True)
    nombre = models.CharField(max_length=150, blank=True)
    distrito = models.CharField(max_length=80, blank=True)
    # Se llena la primera vez que el usuario confirma su celular con un código.
    verificado_en = models.DateTimeField(null=True, blank=True)

    is_active = models.BooleanField("activo", default=True)
    is_staff = models.BooleanField("entra a Django Admin", default=False)

    objects = GestorDeUsuarios()

    USERNAME_FIELD = "celular"
    REQUIRED_FIELDS: list[str] = []

    class Meta:
        db_table = "usuarios"
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"

    def __str__(self) -> str:
        return self.nombre or self.celular


class Direccion(ModeloBase):
    """Dirección guardada de un usuario. La columna edificio_id llega en la etapa 6, con B2B."""

    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name="direcciones")
    direccion = models.CharField(max_length=255)
    # Punto GPS en PostGIS. `geography` hace que las distancias salgan en metros.
    ubicacion = gis.PointField(geography=True)

    class Meta:
        db_table = "direcciones"
        verbose_name = "dirección"
        verbose_name_plural = "direcciones"
        ordering = ["-creado_en"]

    def __str__(self) -> str:
        return self.direccion


class Consentimiento(ModeloBase):
    """Un consentimiento otorgado. No se borra: al revocarlo se anota la fecha.

    Si el usuario vuelve a otorgarlo se crea una fila nueva, y así queda la historia completa.
    """

    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name="consentimientos")
    tipo = models.CharField(
        max_length=24,
        choices=[(t.value, ETIQUETAS_DE_CONSENTIMIENTO[t]) for t in TipoDeConsentimiento],
    )
    otorgado_en = models.DateTimeField(default=timezone.now)
    revocado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "consentimientos"
        verbose_name = "consentimiento"
        verbose_name_plural = "consentimientos"
        ordering = ["-otorgado_en"]
        constraints = [
            # Un solo consentimiento vigente por usuario y tipo.
            models.UniqueConstraint(
                fields=["usuario", "tipo"],
                condition=models.Q(revocado_en__isnull=True),
                name="consentimiento_vigente_unico",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.tipo} de {self.usuario_id}"


class Dispositivo(ModeloBase):
    """Una instalación de la app, con su token de Firebase para enviarle push."""

    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name="dispositivos")
    token_push = models.CharField(max_length=512, unique=True)

    class Meta:
        db_table = "dispositivos"
        verbose_name = "dispositivo"
        verbose_name_plural = "dispositivos"

    def __str__(self) -> str:
        return f"dispositivo de {self.usuario_id}"


class CodigoOtp(ModeloBase):
    """Huella de un código de ingreso. El código en sí nunca se guarda."""

    # No es clave foránea: el usuario puede no existir todavía.
    celular = models.CharField(max_length=20)
    codigo_hash = models.CharField(max_length=64)
    expira_en = models.DateTimeField()
    intentos = models.PositiveSmallIntegerField(default=0)
    usado_en = models.DateTimeField(null=True, blank=True)
    canal = models.CharField(
        max_length=10,
        choices=[(c.value, c.value) for c in Canal],
        default=Canal.WHATSAPP.value,
    )
    # Lo devuelve Meta al enviar; sirve para cruzarlo con el webhook de entrega.
    id_mensaje = models.CharField(max_length=128, blank=True)

    class Meta:
        db_table = "codigos_otp"
        verbose_name = "código de ingreso"
        verbose_name_plural = "códigos de ingreso"
        indexes = [models.Index(fields=["celular", "-creado_en"], name="codigos_otp_celular_idx")]

    def __str__(self) -> str:
        return f"código para {self.celular}"
