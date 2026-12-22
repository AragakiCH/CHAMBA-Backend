"""Ajustes comunes a todos los entornos.

Los valores que cambian entre entornos (claves, base de datos, Redis) se leen de
variables de entorno. Fuera de Docker se pueden poner en un archivo .env en la raíz;
hay una plantilla en .env.example.
"""

from datetime import timedelta
from pathlib import Path

import environ
from celery.schedules import crontab

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env")

# ------------------------------------------------------------------ seguridad
# local.py y pruebas.py ponen una clave de desarrollo; produccion.py la exige.
SECRET_KEY = env("SECRET_KEY", default="")
DEBUG = False
ALLOWED_HOSTS: list[str] = env.list("ALLOWED_HOSTS", default=[])

# ------------------------------------------------------------------ apps
APPS_DE_DJANGO = [
    "daphne",  # primero: hace que runserver sirva ASGI (HTTP y WebSocket)
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.gis",  # GeoDjango: columnas de ubicación sobre PostGIS
    "django.contrib.postgres",  # búsquedas sin tildes (unaccent) para comparar distritos
]

APPS_DE_TERCEROS = [
    "rest_framework",
    "drf_spectacular",
    "channels",
]

# Una app por módulo del negocio. Se agregan a medida que avanza cada etapa:
# b2b, preguntas, pagos, comprobantes, liquidaciones, contabilidad y ops todavía no existen.
APPS_DE_CHAMBA = [
    "apps.comun",
    "apps.cuentas",
    "apps.notificaciones",
    "apps.precios",
    "apps.solicitudes",
    "apps.tecnicos",
    "apps.ofertas",
]

INSTALLED_APPS = APPS_DE_DJANGO + APPS_DE_TERCEROS + APPS_DE_CHAMBA

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
ASGI_APPLICATION = "config.asgi.application"

# Solo las usa Django Admin: las pantallas de la app son de Flutter.
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# ------------------------------------------------------------------ base de datos
# PostgreSQL con PostGIS. La URL usa el esquema postgis:// para activar GeoDjango.
DATABASES = {
    "default": env.db(
        "DATABASE_URL",
        default="postgis://chamba:chamba@localhost:5432/chamba",
    ),
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ------------------------------------------------------------------ usuarios
# Modelo de usuario propio: se entra con el celular, no con username.
# Debe estar definido antes de la primera migración; por eso existe desde la etapa 0.
AUTH_USER_MODEL = "cuentas.Usuario"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ------------------------------------------------------------------ idioma y hora
LANGUAGE_CODE = "es-pe"
TIME_ZONE = "America/Lima"
USE_I18N = True
USE_TZ = True  # en la base todo se guarda en UTC

# ------------------------------------------------------------------ estáticos (Django Admin)
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# ------------------------------------------------------------------ archivos subidos
# Dos almacenes (ver apps/comun/almacenes.py):
# - "default" es el público: fotos del portafolio, con dirección bajo /media/.
# - "privado": DNI, selfie y antecedentes. Sin dirección; se descargan por un endpoint
#   que comprueba quién los pide.
# Aquí ambos son carpetas dentro de media/. En producción serán un almacenamiento tipo S3.
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"


def almacenes_en(carpeta: Path) -> dict:
    """La configuración de STORAGES con los archivos subidos dentro de `carpeta`."""
    return {
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
            "OPTIONS": {"location": carpeta / "publico"},
        },
        "privado": {
            "BACKEND": "apps.comun.almacenes.CarpetaPrivada",
            "OPTIONS": {"location": carpeta / "privado"},
        },
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


STORAGES = almacenes_en(MEDIA_ROOT)

# ------------------------------------------------------------------ API
REST_FRAMEWORK = {
    # Cerrado por defecto: cada vista pública lo declara de forma explícita.
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    # Las apps entran con el JWT que reciben tras el OTP. La sesión es la de Django Admin.
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # Todos los errores salen con la misma forma: {codigo, mensaje, detalles}.
    "EXCEPTION_HANDLER": "apps.comun.api.errores.manejar_excepcion",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "CHAMBA API",
    "DESCRIPTION": "Contrato del backend de CHAMBA. De este archivo se genera el cliente Dart.",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": "/api/v1",
    # Nombre fijo para cada enum del contrato. Sin esto, dos campos llamados `estado`
    # con valores distintos chocan al generar el cliente Dart.
    "ENUM_NAME_OVERRIDES": {
        "EstadoDeSaludEnum": "apps.comun.api.serializers.ESTADOS_DE_SALUD",
        "TipoDeConsentimientoEnum": "apps.cuentas.api.serializers.TIPOS_DE_CONSENTIMIENTO",
        "NivelEnum": "apps.precios.api.serializers.NIVELES",
        "ModoEnum": "apps.precios.api.serializers.MODOS",
        "EstadoDeTecnicoEnum": "apps.tecnicos.api.serializers.ESTADOS_DE_TECNICO",
        "EstadoDeDocumentoEnum": "apps.tecnicos.api.serializers.ESTADOS_DE_DOCUMENTO",
        "TipoDeDocumentoEnum": "apps.tecnicos.api.serializers.TIPOS_DE_DOCUMENTO",
        "DocumentoQueSeSubeEnum": "apps.tecnicos.api.serializers.DOCUMENTOS_QUE_SE_SUBEN",
        "EstadoDeSolicitudEnum": "apps.solicitudes.api.serializers.ESTADOS_DE_SOLICITUD",
        "AccionDeSolicitudEnum": "apps.solicitudes.api.serializers.ACCIONES_DE_SOLICITUD",
        "MomentoDeFotoEnum": "apps.solicitudes.api.serializers.MOMENTOS_DE_FOTO",
        "FotoDelTecnicoEnum": "apps.solicitudes.api.serializers.FOTOS_DEL_TECNICO",
        "EstadoDeOfertaEnum": "apps.ofertas.api.serializers.ESTADOS_DE_OFERTA",
        "EstadoDeAmpliacionEnum": "apps.ofertas.api.serializers.ESTADOS_DE_AMPLIACION",
    },
}

# ------------------------------------------------------------------ sesión (JWT)
# Token de acceso corto y refresco largo: el usuario pide pocos códigos y baja el costo.
# Cada renovación entrega un refresco nuevo, así que la sesión dura mientras se use.
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=env.int("JWT_MINUTOS_DE_ACCESO", default=15)),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=env.int("JWT_DIAS_DE_REFRESCO", default=30)),
    "ROTATE_REFRESH_TOKENS": True,
    "USER_ID_FIELD": "id",
}

# ------------------------------------------------------------------ ingreso por OTP
# Secreto con el que se calcula la huella de los códigos. Obligatorio en producción.
OTP_SECRETO = env("OTP_SECRETO", default="")
# Por dónde sale el código: "whatsapp" (Meta), "consola" (desarrollo) o "memoria" (pruebas).
CANAL_DE_CODIGOS = env("CANAL_DE_CODIGOS", default="whatsapp")
WHATSAPP_TOKEN = env("WHATSAPP_TOKEN", default="")
WHATSAPP_ID_DEL_NUMERO = env("WHATSAPP_ID_DEL_NUMERO", default="")
WHATSAPP_PLANTILLA_DE_CODIGO = env("WHATSAPP_PLANTILLA_DE_CODIGO", default="codigo_ingreso")
WHATSAPP_IDIOMA = env("WHATSAPP_IDIOMA", default="es")
WHATSAPP_VERSION_DEL_API = env("WHATSAPP_VERSION_DEL_API", default="v26.0")

# ------------------------------------------------------------------ pagos
# El cobro real (Culqi) llega en la etapa 5. Mientras tanto, un servicio se puede confirmar
# con un pago simulado, pero solo en desarrollo y en pruebas: local.py y pruebas.py lo
# encienden. En producción no hay variable de entorno que lo prenda.
PAGOS_SIMULADOS = False

# ------------------------------------------------------------------ registro (logs)
# Lo que anota el propio backend sale por la consola del proceso desde el nivel INFO.
# Ahí queda el rastro de Operaciones (apps/comun/auditoria.py) hasta que exista su tabla.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "linea": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"},
    },
    "handlers": {
        "consola": {"class": "logging.StreamHandler", "formatter": "linea"},
    },
    "loggers": {
        "chamba": {"handlers": ["consola"], "level": "INFO", "propagate": False},
    },
}

# ------------------------------------------------------------------ Redis: sockets y colas
REDIS_URL = env("REDIS_URL", default="redis://localhost:6379/0")

CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {"hosts": [REDIS_URL]},
    },
}

CELERY_BROKER_URL = REDIS_URL
CELERY_TIMEZONE = TIME_ZONE
# Tareas programadas. Cada etapa agrega las suyas. Las horas son de Lima.
CELERY_BEAT_SCHEDULE = {
    "limpiar-codigos": {
        "task": "apps.cuentas.tasks.limpiar_codigos",
        "schedule": crontab(hour=3, minute=30),
    },
}
