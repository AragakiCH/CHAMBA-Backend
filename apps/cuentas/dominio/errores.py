from apps.comun.errores import (
    Conflicto,
    DemasiadasSolicitudes,
    NoAutenticado,
    NoEncontrado,
    NoPermitido,
    ReglaIncumplida,
)


class CelularInvalido(ReglaIncumplida):
    codigo = "celular_invalido"


class DocumentoInvalido(ReglaIncumplida):
    codigo = "documento_invalido"


class DocumentoBloqueado(Conflicto):
    """El DNI de un técnico lo verifica Operaciones: después de eso no se cambia a mano."""

    codigo = "documento_bloqueado"

    def __init__(self) -> None:
        super().__init__(
            "El DNI de un técnico lo verifica Operaciones. Para corregirlo, escríbenos."
        )


class CodigoInvalido(ReglaIncumplida):
    """Error genérico del ingreso: no dice si el código era incorrecto, venció o se bloqueó."""

    codigo = "codigo_invalido"

    def __init__(self) -> None:
        super().__init__("El código no es válido o ya venció. Pide uno nuevo.")


class DemasiadosEnvios(DemasiadasSolicitudes):
    """Se pasó el límite de códigos para ese número."""

    codigo = "demasiados_envios"

    def __init__(self, reintentar_en: int) -> None:
        super().__init__(
            f"Espera {reintentar_en} segundos para pedir otro código.",
            detalles={"reintentar_en": reintentar_en},
        )


class SesionInvalida(NoAutenticado):
    """El token de refresco no sirve: venció, está mal formado o su usuario ya no existe."""

    codigo = "sesion_invalida"

    def __init__(self) -> None:
        super().__init__("Tu sesión venció. Vuelve a ingresar con tu celular.")


class CuentaSuspendida(NoPermitido):
    codigo = "cuenta_suspendida"

    def __init__(self) -> None:
        super().__init__("Tu cuenta está suspendida. Escríbenos para revisarla.")


class DispositivoNoEncontrado(NoEncontrado):
    codigo = "dispositivo_no_encontrado"


class DireccionNoEncontrada(NoEncontrado):
    codigo = "direccion_no_encontrada"


class ConsentimientoNoVigente(NoEncontrado):
    codigo = "consentimiento_no_vigente"
