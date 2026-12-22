"""Avisos hacia afuera: WhatsApp hoy; SMS y push más adelante.

Cada proveedor es un "canal" detrás de la misma interfaz (canales/base.py), para poder
cambiarlo o reemplazarlo por un doble en las pruebas. La tabla `notificaciones` (la
bandeja de avisos del usuario) llega en la etapa 4.

Las otras apps solo usan services.py de esta app.
"""
