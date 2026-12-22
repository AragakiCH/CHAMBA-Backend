"""Consultas de lectura de precios."""

from datetime import datetime

from django.db.models import Max
from django.utils import timezone

from apps.comun.modos import Modo
from apps.comun.niveles import Nivel

from .dominio import Cotizacion, Parametros, TotalSolicitud
from .dominio import claves as dominio_claves
from .dominio import cotizar as _cotizar
from .dominio import total_solicitud as _total_solicitud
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


# ------------------------------------------------------------------ para las demás apps
# Una solicitud guarda con qué versión de parámetros se publicó. Todo lo que se cotiza
# sobre ella usa esa versión, aunque después Operaciones cambie una comisión.
def cotizar(
    neto: int, *, nivel: Nivel | str, modo: Modo | str, parametros: Parametros
) -> Cotizacion:
    """Cuánto paga el cliente por ese neto. `parametros` sale de `parametros_de(version)`."""
    return _cotizar(neto, Nivel(nivel), Modo(modo), parametros)


def total_de_solicitud(
    neto: int,
    ampliaciones_aprobadas: list[int],
    *,
    nivel: Nivel | str,
    modo: Modo | str,
    parametros: Parametros,
) -> TotalSolicitud:
    """Precio final: el neto acordado más las ampliaciones que el cliente aprobó."""
    return _total_solicitud(neto, ampliaciones_aprobadas, Nivel(nivel), Modo(modo), parametros)
