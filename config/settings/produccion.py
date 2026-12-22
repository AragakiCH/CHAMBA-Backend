"""Ajustes de producción. Todo secreto llega por variable de entorno."""

from .base import *  # noqa: F403
from .base import env

DEBUG = False
SECRET_KEY = env("SECRET_KEY")  # obligatoria: sin ella el proceso no arranca
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS")
OTP_SECRETO = env("OTP_SECRETO")  # obligatoria, y distinta de SECRET_KEY

# El balanceador termina HTTPS y reenvía por HTTP con esta cabecera.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
