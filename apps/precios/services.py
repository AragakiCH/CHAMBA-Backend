"""Casos de uso de precios que escriben: editar los parámetros del motor."""

from collections.abc import Mapping
from datetime import datetime

from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone

from apps.comun import auditoria
from apps.comun.errores import Conflicto

from . import selectors
from .dominio import ParametroInvalido, Parametros
from .dominio import claves as dominio_claves
from .models import Parametro


def editar_parametros(
    *,
    cambios: Mapping[str, str],
    editado_por,
    vigente_desde: datetime | None = None,
) -> Parametros:
    """Crea una versión nueva con los parámetros que cambian. Las anteriores no se tocan.

    Lo ya cotizado conserva su versión, así que no se altera. `vigente_desde` permite
    programar el cambio para una fecha futura; si no llega, rige desde ahora.
    """
    ahora = timezone.now()
    vigente_desde = vigente_desde or ahora

    with transaction.atomic():
        ultima = selectors.ultima_version()
        actuales = selectors.valores_de(ultima)

        nuevos = {
            nombre: dominio_claves.normalizar(nombre, texto) for nombre, texto in cambios.items()
        }
        nuevos = {
            nombre: valor
            for nombre, valor in nuevos.items()
            if nombre not in actuales
            or dominio_claves.interpretar(nombre, actuales[nombre])
            != dominio_claves.interpretar(nombre, valor)
        }
        if not nuevos:
            raise ParametroInvalido("Ningún valor cambia respecto de la última versión.")

        ultima_vigencia = Parametro.objects.aggregate(v=Max("vigente_desde"))["v"]
        if ultima_vigencia and vigente_desde < ultima_vigencia:
            raise Conflicto(
                "La vigencia no puede ser anterior a la de la última versión.",
                detalles={"ultima_vigencia": ultima_vigencia.isoformat()},
            )

        version = ultima + 1
        # Arma el juego completo antes de guardar: valida rangos y que no falte nada.
        parametros = dominio_claves.construir(version, {**actuales, **nuevos})
        try:
            Parametro.objects.bulk_create(
                Parametro(
                    clave=nombre,
                    valor=valor,
                    version=version,
                    vigente_desde=vigente_desde,
                    editado_por=editado_por,
                )
                for nombre, valor in nuevos.items()
            )
        except IntegrityError:
            raise Conflicto(
                "Otra persona editó los parámetros a la vez. Vuelve a intentar."
            ) from None

    auditoria.registrar(
        "parametros.editar",
        por=editado_por,
        objeto=f"parametros:v{version}",
        claves=",".join(sorted(nuevos)),
    )
    return parametros
