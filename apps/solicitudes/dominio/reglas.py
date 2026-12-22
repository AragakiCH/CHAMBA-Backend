"""Guardas de la solicitud: lo que el servicio valida antes de pedir una transición.

`estados.py` dice quién puede pedir qué. Estas funciones revisan las condiciones de
cada caso (el código coincide, el técnico está en el domicilio, hay fotos de cierre).
Las que empiezan con `exigir_` lanzan un error de negocio si la condición no se cumple.
"""

import hmac
import math
import secrets
from datetime import datetime, timedelta

from apps.comun.contacto import exigir_sin_contacto

from .errores import (
    AmpliacionPendiente,
    DetalleRequerido,
    FaltanFotosDeCierre,
    FueraDelDomicilio,
    MotivoObligatorio,
    NoEsPrecioFijo,
    SolicitudNoEditable,
)
from .estados import ESTADOS_ABIERTOS, ESTADOS_TRAS_MATCH, Estado

# ------------------------------------------------------------------ lo que escribe el cliente
VENTANA_POR_DEFECTO = "lo antes posible"
LARGO_DE_LA_VENTANA = 80
LARGO_DEL_DETALLE = 1_000


def exigir_detalle(detalle: str | None) -> str:
    """El detalle del problema: obligatorio y sin datos de contacto. Lo ven todos los técnicos."""
    limpio = exigir_sin_contacto(detalle)
    if not limpio:
        raise DetalleRequerido("Cuéntanos qué necesitas.")
    return limpio[:LARGO_DEL_DETALLE]


def limpiar_ventana(ventana: str | None) -> str:
    """Para cuándo quiere el servicio. Si no dice nada, es lo antes posible."""
    limpia = " ".join((ventana or "").split())
    return limpia[:LARGO_DE_LA_VENTANA] or VENTANA_POR_DEFECTO


def exigir_editable(estado: Estado | str) -> None:
    """Guarda de actualizar: solo mientras la solicitud recibe ofertas."""
    if Estado(estado) not in ESTADOS_ABIERTOS:
        raise SolicitudNoEditable(
            "La solicitud ya no se puede actualizar: tiene técnico asignado o está cerrada.",
            detalles={"estado": str(estado)},
        )


# ------------------------------------------------------------------ código de llegada
# El cliente dicta su código en la puerta y el técnico lo escribe en su app.
# Se guarda legible en solicitudes.codigo porque el cliente tiene que volver a verlo.
LARGO_DEL_CODIGO = 4
MAX_INTENTOS_DEL_CODIGO = 5


def generar_codigo_de_llegada() -> str:
    """Cuatro dígitos al azar, con ceros a la izquierda si hace falta: "0482"."""
    return f"{secrets.randbelow(10**LARGO_DEL_CODIGO):0{LARGO_DEL_CODIGO}d}"


def codigo_bloqueado(intentos_fallidos: int) -> bool:
    """Con cinco intentos fallidos ya no se acepta ningún código."""
    return intentos_fallidos >= MAX_INTENTOS_DEL_CODIGO


def codigo_coincide(esperado: str, ingresado: str) -> bool:
    """Compara solo los dígitos, para aceptar "48 21" igual que "4821"."""
    limpio = "".join(c for c in ingresado if c.isdigit())
    return hmac.compare_digest(esperado.encode(), limpio.encode())


# ------------------------------------------------------------------ geocerca
RADIO_DE_LA_TIERRA_M = 6_371_000
# Valor propuesto. El simulador da por válida una llegada "a 80 m del domicilio".
RADIO_DE_LLEGADA_M = 100


def distancia_en_metros(lat_a: float, lon_a: float, lat_b: float, lon_b: float) -> float:
    """Distancia en línea recta entre dos puntos GPS (fórmula del haversine)."""
    fi_a, fi_b = math.radians(lat_a), math.radians(lat_b)
    delta_fi = fi_b - fi_a
    delta_lambda = math.radians(lon_b - lon_a)
    a = (
        math.sin(delta_fi / 2) ** 2
        + math.cos(fi_a) * math.cos(fi_b) * math.sin(delta_lambda / 2) ** 2
    )
    return 2 * RADIO_DE_LA_TIERRA_M * math.asin(math.sqrt(a))


def exigir_llegada_al_domicilio(
    *,
    lat_tecnico: float,
    lon_tecnico: float,
    lat_domicilio: float,
    lon_domicilio: float,
    radio_m: float = RADIO_DE_LLEGADA_M,
) -> None:
    """Guarda de `llegar`: el técnico marca que llegó solo si está cerca del domicilio."""
    distancia = distancia_en_metros(lat_tecnico, lon_tecnico, lat_domicilio, lon_domicilio)
    if distancia > radio_m:
        raise FueraDelDomicilio(
            f"Estás a {distancia:.0f} m del domicilio; acércate a menos de {radio_m:.0f} m.",
            detalles={"distancia_m": round(distancia), "radio_m": radio_m},
        )


# ------------------------------------------------------------------ versiones
def siguiente_version(version: int) -> int:
    """Cada actualización del cliente sube la versión de uno en uno."""
    return version + 1


# ------------------------------------------------------------------ otras guardas
def exigir_precio_fijo(*, es_precio_fijo: bool) -> None:
    """Guarda de `aceptar_precio_fijo`: solo vale en solicitudes a precio fijo."""
    if not es_precio_fijo:
        raise NoEsPrecioFijo("Esta solicitud no es a precio fijo: envía una oferta.")


def exigir_cierre_completo(*, fotos_de_cierre: int, ampliaciones_pendientes: int) -> None:
    """Guarda de `terminar`: fotos del después subidas y ninguna ampliación sin responder."""
    if ampliaciones_pendientes > 0:
        raise AmpliacionPendiente("Hay una ampliación esperando respuesta del cliente.")
    if fotos_de_cierre < 1:
        raise FaltanFotosDeCierre("Sube la foto del después antes de terminar.")


def exigir_motivo(motivo: str | None) -> str:
    """Guarda de `disputar`: el motivo es obligatorio. Devuelve el motivo sin espacios sobrantes."""
    limpio = (motivo or "").strip()
    if not limpio:
        raise MotivoObligatorio("Cuéntanos el motivo del reclamo.")
    return limpio


def es_cancelacion_tras_match(estado_anterior: Estado) -> bool:
    """Cancelar después del match tiene costo: si cancela el cliente cuenta como señal
    de fuga, y si cancela el técnico baja su cumplimiento."""
    return estado_anterior in ESTADOS_TRAS_MATCH


# ------------------------------------------------------------------ relojes
HORAS_PARA_EXPIRAR = 24  # publicada sin ofertas
HORAS_PARA_AUTOCONFIRMAR = 24  # terminado sin reclamo: conformidad tácita


def expira_en(publicada_en: datetime) -> datetime:
    return publicada_en + timedelta(hours=HORAS_PARA_EXPIRAR)


def se_autoconfirma_en(terminado_en: datetime) -> datetime:
    return terminado_en + timedelta(hours=HORAS_PARA_AUTOCONFIRMAR)
