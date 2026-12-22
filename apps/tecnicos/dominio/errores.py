from apps.comun.errores import Conflicto, NoEncontrado, ReglaIncumplida


# ------------------------------------------------------------------ registro
class YaEsTecnico(Conflicto):
    codigo = "ya_es_tecnico"


class RolNoAdmiteRegistro(Conflicto):
    """Solo una cuenta de cliente puede convertirse en técnico: un celular, un rol."""

    codigo = "rol_no_admite_registro"


class TerminosNoAceptados(ReglaIncumplida):
    codigo = "terminos_no_aceptados"


class DniRequerido(ReglaIncumplida):
    codigo = "dni_requerido"


class OficiosInvalidos(ReglaIncumplida):
    codigo = "oficios_invalidos"


class RucInvalido(ReglaIncumplida):
    codigo = "ruc_invalido"


# ------------------------------------------------------------------ documentos y examen
class TipoDeDocumentoInvalido(ReglaIncumplida):
    codigo = "tipo_de_documento_invalido"


class ExamenNoAprobado(ReglaIncumplida):
    codigo = "examen_no_aprobado"


# ------------------------------------------------------------------ estado
class EstadoNoPermite(Conflicto):
    """El técnico no está en un estado que admita esa acción."""

    codigo = "estado_no_permite"


class RequisitosIncompletos(Conflicto):
    """Falta algo para aprobarlo. `detalles.faltan` dice qué."""

    codigo = "requisitos_incompletos"


class TecnicoNoActivo(Conflicto):
    codigo = "tecnico_no_activo"


# ------------------------------------------------------------------ no encontrados
class TecnicoNoEncontrado(NoEncontrado):
    codigo = "tecnico_no_encontrado"


class DocumentoNoEncontrado(NoEncontrado):
    codigo = "documento_no_encontrado"


class FotoNoEncontrada(NoEncontrado):
    codigo = "foto_no_encontrada"
