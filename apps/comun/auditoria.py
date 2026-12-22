"""Rastro de las acciones de Operaciones.

Todo servicio que usa Operaciones (aprobar un técnico, aplicar un strike, cambiar un
parámetro) llama a `registrar`. Por ahora el rastro va al registro del proceso; la tabla
de auditoría llega en la etapa 7.
"""

import logging

registro = logging.getLogger("chamba.auditoria")


def registrar(accion: str, *, por, objeto, **datos) -> None:
    """Anota quién hizo qué y sobre qué.

    `por` es el usuario de Operaciones (o None si fue el sistema) y `objeto` el registro
    afectado, o un texto que lo nombre. En `datos` no deben ir secretos ni datos personales.

        tecnico.nivel por=<id del usuario> objeto=Tecnico:<id> de=base a=pro
    """
    quien = getattr(por, "id", "sistema")
    sobre = objeto if isinstance(objeto, str) else f"{type(objeto).__name__}:{objeto.id}"
    detalle = "".join(f" {clave}={valor}" for clave, valor in datos.items())
    registro.info("%s por=%s objeto=%s%s", accion, quien, sobre, detalle)
