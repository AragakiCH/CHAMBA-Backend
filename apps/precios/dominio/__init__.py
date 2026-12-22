"""Dominio de precios: Python puro, sin Django ni base de datos.

Lo que las otras capas usan de aquí:

    from apps.precios.dominio import cotizar, total_solicitud, Nivel, Modo
"""

from apps.comun.modos import Modo

from .cotizacion import Cotizacion, TotalSolicitud, costo_fiscal, cotizar, total_solicitud
from .errores import MontoInvalido, NivelDesconocido, ParametroInvalido
from .fiscal import aporte_consumo, cuota_nrus, partir_boletas
from .parametros import PARAMETROS_DEL_SIMULADOR, Nivel, Parametros

__all__ = [
    "PARAMETROS_DEL_SIMULADOR",
    "Cotizacion",
    "Modo",
    "MontoInvalido",
    "Nivel",
    "NivelDesconocido",
    "ParametroInvalido",
    "Parametros",
    "TotalSolicitud",
    "aporte_consumo",
    "costo_fiscal",
    "cotizar",
    "cuota_nrus",
    "partir_boletas",
    "total_solicitud",
]
