"""Ayudas de las pruebas de cuentas. Las comunes a todas las apps están en /conftest.py.

Los imports de Django van dentro de cada ayuda, para que las pruebas del dominio
(test_dominio.py) se puedan correr sin Django: `pytest -p no:django`.
"""

import pytest

CELULAR = "+51987654321"


@pytest.fixture(autouse=True)
def _bandeja_vacia():
    """Cada prueba empieza sin códigos enviados."""
    from apps.notificaciones.canales import memoria

    memoria.ENVIADOS.clear()
    yield
    memoria.ENVIADOS.clear()


@pytest.fixture
def pedir_codigo(cliente_http, django_capture_on_commit_callbacks):
    """Pide un código por la API y devuelve el que "llegó" al celular."""
    from apps.notificaciones.canales import memoria

    def _pedir(celular: str = CELULAR) -> str:
        # El envío se encola después del commit; aquí se ejecuta en el momento.
        with django_capture_on_commit_callbacks(execute=True):
            respuesta = cliente_http.post("/api/v1/auth/otp/solicitar", {"celular": celular})
        assert respuesta.status_code == 200, respuesta.json()
        return memoria.ENVIADOS[-1].codigo

    return _pedir
