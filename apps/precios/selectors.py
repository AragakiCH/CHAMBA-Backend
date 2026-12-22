"""Consultas de lectura de precios."""

from datetime import datetime

from django.db.models import Max
from django.utils import timezone

from .dominio import Parametros
from .dominio import claves as dominio_claves
from .models import Parametro


def version_vigente(ahora: datetime | None = None) -> int:
    """La versión más alta que ya entró en vigencia."""
    ahora = ahora or timezone.now()
    version = Parametro.objects.filter(vigente_desde__lte=ahora).aggregate(v=Max("version"))["v"]
    if version is None:
        raise RuntimeError("La tabla parametros está vacía: falta correr `manage.py migrate`.")
    return version


def ultima_version() -> int:
    """La versión más alta guardada, aunque todavía no esté vigente."""
    return Parametro.objects.aggregate(v=Max("version"))["v"] or 0


def valores_de(version: int) -> dict[str, str]:
    """Para cada clave, su valor en esa versión: la fila más reciente que no pase de ella."""
    filas = (
        Parametro.objects.filter(version__lte=version)
        .order_by("clave", "-version")
        .distinct("clave")
        .values_list("clave", "valor")
    )
    return dict(filas)


def parametros_de(version: int) -> Parametros:
    """El juego de parámetros de una versión, como lo recibe el motor de precios."""
    return dominio_claves.construir(version, valores_de(version))


def parametros_vigentes() -> Parametros:
    """Con qué números se cotiza ahora mismo."""
    return parametros_de(version_vigente())
