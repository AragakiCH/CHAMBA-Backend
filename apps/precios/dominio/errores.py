from apps.comun.errores import ReglaIncumplida


class MontoInvalido(ReglaIncumplida):
    codigo = "monto_invalido"


class NivelDesconocido(ReglaIncumplida):
    codigo = "nivel_desconocido"


class ParametroInvalido(ReglaIncumplida):
    codigo = "parametro_invalido"
