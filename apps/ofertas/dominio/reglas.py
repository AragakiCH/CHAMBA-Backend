"""Lo que se valida de una oferta y de una ampliación antes de guardarlas."""

from .errores import ConceptoRequerido, LlegadaInvalida, MontoDeOfertaInvalido

# Valores propuestos. El neto va en céntimos: S/ 10 como mínimo y S/ 50 000 como máximo.
NETO_MINIMO = 1_000
NETO_MAXIMO = 5_000_000
# El técnico dice en cuántos minutos llega; a lo más, una semana.
LLEGADA_MAXIMA_MIN = 7 * 24 * 60
LARGO_DEL_MENSAJE = 300
LARGO_DEL_CONCEPTO = 200


def exigir_neto(neto: int) -> None:
    """El neto es lo que recibe el técnico, en céntimos enteros."""
    if isinstance(neto, bool) or not isinstance(neto, int):
        raise MontoDeOfertaInvalido("El monto va en céntimos enteros.")
    if not NETO_MINIMO <= neto <= NETO_MAXIMO:
        raise MontoDeOfertaInvalido(
            "El monto debe estar entre S/ 10 y S/ 50 000.",
            detalles={"minimo": NETO_MINIMO, "maximo": NETO_MAXIMO},
        )


def exigir_llegada(llegada_min: int) -> None:
    if not 1 <= llegada_min <= LLEGADA_MAXIMA_MIN:
        raise LlegadaInvalida(
            "Indica en cuántos minutos llegas: entre 1 minuto y una semana.",
            detalles={"maximo": LLEGADA_MAXIMA_MIN},
        )


def exigir_concepto(concepto: str | None) -> str:
    """Qué encontró el técnico. Devuelve el texto sin espacios sobrantes."""
    limpio = " ".join((concepto or "").split())
    if not limpio:
        raise ConceptoRequerido("Cuenta qué encontraste para pedir la ampliación.")
    return limpio[:LARGO_DEL_CONCEPTO]
