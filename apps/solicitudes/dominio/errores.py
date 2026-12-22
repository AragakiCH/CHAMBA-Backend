from apps.comun.errores import Conflicto, NoPermitido, ReglaIncumplida


class TransicionInvalida(Conflicto):
    """La solicitud no admite esa acción en su estado actual."""

    codigo = "transicion_invalida"


class RolNoAutorizado(NoPermitido):
    """La acción existe en ese estado, pero no para ese rol."""

    codigo = "rol_no_autorizado"


class CodigoIncorrecto(ReglaIncumplida):
    codigo = "codigo_incorrecto"


class CodigoBloqueado(Conflicto):
    """Se agotaron los intentos del código de llegada."""

    codigo = "codigo_bloqueado"


class FueraDelDomicilio(ReglaIncumplida):
    codigo = "fuera_del_domicilio"


class OfertaDesactualizada(Conflicto):
    """El cliente actualizó la solicitud y el técnico aún no confirmó su oferta."""

    codigo = "oferta_desactualizada"


class NoEsPrecioFijo(ReglaIncumplida):
    codigo = "no_es_precio_fijo"


class FaltanFotosDeCierre(ReglaIncumplida):
    codigo = "faltan_fotos_de_cierre"


class AmpliacionPendiente(Conflicto):
    codigo = "ampliacion_pendiente"


class MotivoObligatorio(ReglaIncumplida):
    codigo = "motivo_obligatorio"
