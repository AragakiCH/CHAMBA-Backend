"""Dominio de solicitudes: Python puro, sin Django ni base de datos.

- estados.py: qué estados existen y qué transición puede pedir cada rol.
- reglas.py:  las guardas que el servicio valida antes de una transición.
- fotos.py:   quién sube cada foto, en qué momento, y quién puede verla.
- zona.py:    cómo se comparan los distritos del técnico y de la solicitud.
- errores.py: los errores de negocio de esta app.
"""
