from apps.comun.errores import Conflicto, NoEncontrado, NoPermitido, ReglaIncumplida


# ------------------------------------------------------------------ al ofertar
class OficioNoHabilitado(NoPermitido):
    """El técnico no ejerce el oficio que pide la solicitud."""

    codigo = "oficio_no_habilitado"


class FueraDeTuZona(NoPermitido):
    """La solicitud es de otro distrito."""

    codigo = "fuera_de_tu_zona"


class MontoDeOfertaInvalido(ReglaIncumplida):
    codigo = "monto_de_oferta_invalido"


class LlegadaInvalida(ReglaIncumplida):
    codigo = "llegada_invalida"


class SolicitudAPrecioFijo(Conflicto):
    """Las solicitudes a precio fijo no reciben ofertas: se aceptan tal cual."""

    codigo = "solicitud_a_precio_fijo"


# ------------------------------------------------------------------ al confirmar o elegir
class OfertaNoVigente(Conflicto):
    """La oferta fue reemplazada, descartada o ya se eligió."""

    codigo = "oferta_no_vigente"


class OfertaDesactualizada(Conflicto):
    """El cliente actualizó la solicitud y el técnico aún no confirmó su oferta."""

    codigo = "oferta_desactualizada"


class OfertaYaEstaAlDia(Conflicto):
    """Se pidió confirmar una oferta que no estaba desactualizada."""

    codigo = "oferta_ya_esta_al_dia"


class TecnicoNoDisponible(Conflicto):
    """El técnico de esa oferta ya no está activo."""

    codigo = "tecnico_no_disponible"


# ------------------------------------------------------------------ ampliaciones
class ConceptoRequerido(ReglaIncumplida):
    codigo = "concepto_requerido"


class YaHayUnaAmpliacionPendiente(Conflicto):
    codigo = "ampliacion_pendiente"


class AmpliacionYaRespondida(Conflicto):
    codigo = "ampliacion_ya_respondida"


# ------------------------------------------------------------------ no encontrados
class OfertaNoEncontrada(NoEncontrado):
    codigo = "oferta_no_encontrada"


class AmpliacionNoEncontrada(NoEncontrado):
    codigo = "ampliacion_no_encontrada"
