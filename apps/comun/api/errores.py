"""Traduce los errores a HTTP. Toda respuesta de error tiene la misma forma:

    {"codigo": "transicion_invalida", "mensaje": "...", "detalles": null}

`codigo` es estable y es lo que lee la app; `mensaje` es para personas.
"""

from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler

from apps.comun.errores import (
    Conflicto,
    DemasiadasSolicitudes,
    ErrorDeDominio,
    NoAutenticado,
    NoEncontrado,
    NoPermitido,
    ReglaIncumplida,
)

# De la categoría más específica a la más general.
ESTADO_HTTP_POR_CATEGORIA = (
    (NoAutenticado, status.HTTP_401_UNAUTHORIZED),
    (NoPermitido, status.HTTP_403_FORBIDDEN),
    (NoEncontrado, status.HTTP_404_NOT_FOUND),
    (Conflicto, status.HTTP_409_CONFLICT),
    (ReglaIncumplida, status.HTTP_422_UNPROCESSABLE_ENTITY),
    (DemasiadasSolicitudes, status.HTTP_429_TOO_MANY_REQUESTS),
    (ErrorDeDominio, status.HTTP_400_BAD_REQUEST),
)


def manejar_excepcion(exc: Exception, context: dict) -> Response | None:
    """Manejador de excepciones de DRF (ver REST_FRAMEWORK en settings)."""
    if isinstance(exc, ErrorDeDominio):
        return Response(
            _cuerpo(exc.codigo, exc.mensaje, exc.detalles),
            status=_estado_http(exc),
        )

    respuesta = exception_handler(exc, context)
    if respuesta is None:
        # Error no previsto: Django responde 500 y lo registra.
        return None

    if isinstance(exc, ValidationError):
        respuesta.data = _cuerpo("validacion", "Hay datos inválidos.", respuesta.data)
    elif isinstance(exc, APIException):
        respuesta.data = _cuerpo(*_codigo_y_mensaje(exc))
    else:
        # Http404 y PermissionDenied de Django: DRF ya armó {"detail": "..."}.
        codigo = "no_encontrado" if respuesta.status_code == 404 else "no_permitido"
        respuesta.data = _cuerpo(codigo, str(respuesta.data.get("detail", "")))
    return respuesta


def _codigo_y_mensaje(exc: APIException) -> tuple[str, str]:
    """DRF trae el detalle como texto; la librería de JWT, como {"detail": ..., "code": ...}."""
    detalle = exc.detail
    if isinstance(detalle, dict) and "detail" in detalle:
        return str(detalle.get("code", exc.default_code)), str(detalle["detail"])
    return str(getattr(detalle, "code", exc.default_code)), str(detalle)


def _estado_http(exc: ErrorDeDominio) -> int:
    for categoria, estado in ESTADO_HTTP_POR_CATEGORIA:
        if isinstance(exc, categoria):
            return estado
    return status.HTTP_400_BAD_REQUEST


def _cuerpo(codigo: str, mensaje: str, detalles=None) -> dict:
    return {"codigo": codigo, "mensaje": mensaje, "detalles": detalles}
