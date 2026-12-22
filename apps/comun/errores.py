"""Errores de negocio. Python puro: el dominio los lanza sin saber nada de HTTP.

La traducción a una respuesta HTTP vive en apps/comun/api/errores.py, que decide el
código de estado según la categoría del error:

    NoAutenticado         -> 401   no hay sesión válida; la app debe volver a ingresar
    NoPermitido           -> 403   el actor no puede hacer eso
    NoEncontrado          -> 404   el recurso no existe para ese actor
    Conflicto             -> 409   el estado actual no admite la acción
    ReglaIncumplida       -> 422   los datos son válidos, pero rompen una regla del negocio
    DemasiadasSolicitudes -> 429   se pasó un límite; `detalles` dice cuánto esperar

Cada app define sus errores heredando de una de estas categorías y poniéndoles un
`codigo` estable, que es lo que la app Flutter usa para decidir qué mostrar.
"""


class ErrorDeDominio(Exception):
    """Base de todos los errores de negocio."""

    codigo = "error_de_dominio"

    def __init__(self, mensaje: str, *, detalles: dict | None = None) -> None:
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.detalles = detalles


class NoAutenticado(ErrorDeDominio):
    codigo = "no_autenticado"


class NoPermitido(ErrorDeDominio):
    codigo = "no_permitido"


class NoEncontrado(ErrorDeDominio):
    codigo = "no_encontrado"


class Conflicto(ErrorDeDominio):
    codigo = "conflicto"


class ReglaIncumplida(ErrorDeDominio):
    codigo = "regla_incumplida"


class DemasiadasSolicitudes(ErrorDeDominio):
    codigo = "demasiadas_solicitudes"
