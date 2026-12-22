"""Lo que las otras apps pueden pedirle a notificaciones."""

from django.conf import settings

from .canales.base import CanalDeCodigos, Envio, ErrorDeEnvio

__all__ = ["Envio", "ErrorDeEnvio", "enviar_codigo_de_ingreso"]


def enviar_codigo_de_ingreso(*, celular: str, codigo: str) -> Envio:
    """Entrega un código de ingreso por el canal configurado en CANAL_DE_CODIGOS."""
    return _canal_de_codigos().enviar_codigo(celular=celular, codigo=codigo)


def _canal_de_codigos() -> CanalDeCodigos:
    nombre = settings.CANAL_DE_CODIGOS
    if nombre == "whatsapp":
        from .canales.whatsapp import CanalWhatsApp

        return CanalWhatsApp(
            token=settings.WHATSAPP_TOKEN,
            id_del_numero=settings.WHATSAPP_ID_DEL_NUMERO,
            plantilla=settings.WHATSAPP_PLANTILLA_DE_CODIGO,
            idioma=settings.WHATSAPP_IDIOMA,
            version=settings.WHATSAPP_VERSION_DEL_API,
        )
    if nombre == "consola":
        from .canales.consola import CanalConsola

        return CanalConsola()
    if nombre == "memoria":
        from .canales.memoria import CanalMemoria

        return CanalMemoria()
    raise ValueError(f"CANAL_DE_CODIGOS desconocido: {nombre!r}")
