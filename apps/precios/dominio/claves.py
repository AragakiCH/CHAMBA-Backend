"""Las claves de la tabla `parametros` y cómo se arman en el objeto `Parametros`.

En la tabla cada parámetro es una fila (clave, valor, versión). El valor se guarda como
texto. Este archivo dice qué claves existen, de qué tipo es cada una y cómo se valida.

Tipos:
    tasa         decimal entre 0 y 1: "0.18"
    monto        céntimos enteros, sin negativos: "70000" es S/ 700
    interruptor  "si" o "no"
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from types import MappingProxyType

from .errores import ParametroInvalido
from .parametros import Nivel, Parametros

TASA = "tasa"
MONTO = "monto"
INTERRUPTOR = "interruptor"


@dataclass(frozen=True, slots=True)
class Clave:
    nombre: str
    tipo: str
    descripcion: str
    por_defecto: str  # el valor de core.js del simulador


_CATALOGO = [
    Clave("igv", TASA, "IGV", "0.18"),
    Clave("markup_base", TASA, "Comisión de CHAMBA con técnicos de nivel Base", "0.20"),
    Clave("markup_pro", TASA, "Comisión de CHAMBA con técnicos de nivel Pro", "0.15"),
    Clave("markup_elite", TASA, "Comisión de CHAMBA con técnicos de nivel Elite", "0.10"),
    Clave(
        "renta_psi",
        TASA,
        "Impuesto a la renta de PSI: 0.10 MYPE Tributario, 0.295 régimen general",
        "0.10",
    ),
    Clave("deducible_nrus", TASA, "Parte de la boleta NRUS que PSI puede deducir", "0"),
    Clave("detraccion_tasa", TASA, "Tasa de detracción en facturas de PSI", "0.12"),
    Clave("detraccion_desde", MONTO, "Total desde el que aplica la detracción", "70000"),
    Clave("tope_boleta", MONTO, "Tope de una boleta del técnico (aporte por consumo)", "70000"),
    Clave("fraccionar_boletas", INTERRUPTOR, "Partir ventas sobre el tope en varias boletas", "si"),
    Clave("aporte_consumo", TASA, "Aporte a pensión por consumo (Ley 32123)", "0.01"),
    Clave("nrus_tramo_1_hasta", MONTO, "Nuevo RUS, categoría 1: ventas del mes hasta", "500000"),
    Clave("nrus_tramo_1_cuota", MONTO, "Nuevo RUS, categoría 1: cuota mensual", "2000"),
    Clave("nrus_tramo_2_hasta", MONTO, "Nuevo RUS, categoría 2: ventas del mes hasta", "800000"),
    Clave("nrus_tramo_2_cuota", MONTO, "Nuevo RUS, categoría 2: cuota mensual", "5000"),
]

CLAVES: Mapping[str, Clave] = MappingProxyType({clave.nombre: clave for clave in _CATALOGO})


def valores_por_defecto() -> dict[str, str]:
    return {clave.nombre: clave.por_defecto for clave in _CATALOGO}


def interpretar(nombre: str, texto: str) -> Decimal | int | bool:
    """Convierte el texto guardado al valor que usa el motor. Valida tipo y rango."""
    clave = CLAVES.get(nombre)
    if clave is None:
        raise ParametroInvalido(f"No existe el parámetro '{nombre}'.")
    texto = str(texto).strip().lower()

    if clave.tipo == INTERRUPTOR:
        if texto in ("si", "sí", "true", "1"):
            return True
        if texto in ("no", "false", "0"):
            return False
        raise ParametroInvalido(f"'{nombre}' es un interruptor: escribe si o no.")

    if clave.tipo == MONTO:
        if not texto.isdigit():
            raise ParametroInvalido(f"'{nombre}' va en céntimos enteros: 70000 es S/ 700.")
        return int(texto)

    try:
        tasa = Decimal(texto)
    except InvalidOperation:
        raise ParametroInvalido(f"'{nombre}' es una tasa: escribe un decimal como 0.18.") from None
    if not tasa.is_finite() or not Decimal(0) <= tasa < Decimal(1):
        raise ParametroInvalido(f"'{nombre}' debe estar entre 0 y 1: 0.18 es 18 %.")
    return tasa


def normalizar(nombre: str, texto: str) -> str:
    """El texto que se guarda: siempre igual para el mismo valor ("Sí" y "1" quedan en "si")."""
    valor = interpretar(nombre, texto)
    if isinstance(valor, bool):
        return "si" if valor else "no"
    if isinstance(valor, Decimal):
        return format(valor.normalize(), "f")
    return str(valor)


def construir(version: int, valores: Mapping[str, str]) -> Parametros:
    """Arma el objeto que recibe el motor de precios a partir de las filas de una versión."""
    faltan = sorted(set(CLAVES) - set(valores))
    if faltan:
        raise ParametroInvalido(f"Faltan parámetros: {', '.join(faltan)}.")
    v = {nombre: interpretar(nombre, valores[nombre]) for nombre in CLAVES}

    if v["nrus_tramo_1_hasta"] >= v["nrus_tramo_2_hasta"]:
        raise ParametroInvalido("La categoría 2 del Nuevo RUS debe llegar más alto que la 1.")

    return Parametros(
        version=version,
        igv=v["igv"],
        markup=MappingProxyType(
            {
                Nivel.BASE: v["markup_base"],
                Nivel.PRO: v["markup_pro"],
                Nivel.ELITE: v["markup_elite"],
            }
        ),
        renta_psi=v["renta_psi"],
        deducible_nrus=v["deducible_nrus"],
        detraccion_tasa=v["detraccion_tasa"],
        detraccion_desde=v["detraccion_desde"],
        tope_boleta=v["tope_boleta"],
        fraccionar_boletas=v["fraccionar_boletas"],
        aporte_consumo=v["aporte_consumo"],
        cuotas_nrus=(
            (v["nrus_tramo_1_hasta"], v["nrus_tramo_1_cuota"]),
            (v["nrus_tramo_2_hasta"], v["nrus_tramo_2_cuota"]),
        ),
    )
