"""Ayudas que comparten las pruebas de todas las apps.

Los imports de Django van dentro de cada ayuda, para que las pruebas de dominio se
puedan correr sin Django: `pytest -p no:django apps/precios/tests/test_dominio.py`.
"""

import pytest

CELULAR = "+51987654321"


@pytest.fixture
def cliente_http():
    """Un cliente HTTP sin sesión."""
    from rest_framework.test import APIClient

    return APIClient()


@pytest.fixture
def sesion_de():
    """Crea un usuario y devuelve un cliente HTTP con su sesión abierta.

    cliente, usuario = sesion_de("+51900000001", rol="ops")
    """
    from rest_framework.test import APIClient

    from apps.cuentas import services
    from apps.cuentas.models import Usuario

    def _sesion(celular: str = CELULAR, **campos):
        usuario = Usuario.objects.create_user(celular, **campos)
        tokens = services._emitir_tokens(usuario)
        cliente = APIClient()
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.acceso}")
        return cliente, usuario

    return _sesion


@pytest.fixture
def rastro():
    """Las líneas que se anotan en la auditoría de Operaciones durante la prueba."""
    import logging

    lineas: list[str] = []

    class Anotador(logging.Handler):
        def emit(self, record):
            lineas.append(record.getMessage())

    registro = logging.getLogger("chamba.auditoria")
    anotador = Anotador()
    registro.addHandler(anotador)
    yield lineas
    registro.removeHandler(anotador)
