from apps.comun.errores import Conflicto, NoEncontrado, NoPermitido, ReglaIncumplida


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


class NoEsPrecioFijo(ReglaIncumplida):
    codigo = "no_es_precio_fijo"


class FaltanFotosDeCierre(ReglaIncumplida):
    codigo = "faltan_fotos_de_cierre"


class AmpliacionPendiente(Conflicto):
    codigo = "ampliacion_pendiente"


class MotivoObligatorio(ReglaIncumplida):
    codigo = "motivo_obligatorio"


# ------------------------------------------------------------------ al pedir y al editar
class PerfilIncompleto(ReglaIncumplida):
    """Sin nombre y DNI no se puede pedir un servicio: van en las boletas."""

    codigo = "perfil_incompleto"


class CategoriaDesconocida(ReglaIncumplida):
    codigo = "categoria_desconocida"


class DistritoRequerido(ReglaIncumplida):
    codigo = "distrito_requerido"


class DetalleRequerido(ReglaIncumplida):
    codigo = "detalle_requerido"


class SinCambios(ReglaIncumplida):
    """Se pidió actualizar la solicitud, pero nada cambió."""

    codigo = "sin_cambios"


class SolicitudNoEditable(Conflicto):
    """Solo se actualiza mientras recibe ofertas; con técnico asignado ya no."""

    codigo = "solicitud_no_editable"


class FotoNoPermitida(Conflicto):
    """Esa foto no corresponde a ese momento del servicio o a ese actor."""

    codigo = "foto_no_permitida"


class DemasiadasFotos(ReglaIncumplida):
    codigo = "demasiadas_fotos"


class PagoRequerido(Conflicto):
    """El servicio se confirma con su pago. El cobro real llega con la etapa de pagos."""

    codigo = "pago_requerido"


# ------------------------------------------------------------------ no encontrados
class SolicitudNoEncontrada(NoEncontrado):
    codigo = "solicitud_no_encontrada"


class FotoNoEncontrada(NoEncontrado):
    codigo = "foto_no_encontrada"
