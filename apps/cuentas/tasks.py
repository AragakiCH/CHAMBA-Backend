"""Tareas de Celery de cuentas. Son delgadas: la lógica está en services.py."""

from celery import shared_task

from apps.notificaciones import services as notificaciones

from . import services


@shared_task(
    autoretry_for=(notificaciones.ErrorDeEnvio,),
    retry_backoff=5,  # reintenta a los 5, 10 y 20 segundos: dentro de la vigencia del código
    max_retries=3,
)
def enviar_otp(otp_id: str, celular: str, codigo: str) -> None:
    """Entrega el código de ingreso y anota el identificador del mensaje.

    El código viaja como argumento de la tarea, así que pasa unos segundos por Redis.
    No se guarda en la base ni se escribe en el registro. No activar los eventos de
    tareas del worker (-E) en producción: incluyen los argumentos.
    """
    envio = notificaciones.enviar_codigo_de_ingreso(celular=celular, codigo=codigo)
    services.registrar_envio(otp_id=otp_id, canal=envio.canal, id_mensaje=envio.id_mensaje)


@shared_task
def limpiar_codigos() -> int:
    """Diaria, 03:30. Borra los códigos de ingreso usados o vencidos."""
    return services.limpiar_codigos()
