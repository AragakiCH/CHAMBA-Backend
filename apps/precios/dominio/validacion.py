from .errores import MontoInvalido


def exigir_monto(centimos: int) -> None:
    """Un monto válido es un int de céntimos, cero o positivo."""
    if isinstance(centimos, bool) or not isinstance(centimos, int):
        raise MontoInvalido(f"El monto va en céntimos enteros; llegó {type(centimos).__name__}.")
    if centimos < 0:
        raise MontoInvalido("El monto no puede ser negativo.")
