"""Ayudas que comparten las pruebas de todas las apps.

Los imports de Django van dentro de cada ayuda, para que las pruebas de dominio se
puedan correr sin Django: `pytest -p no:django apps/precios/tests/test_dominio.py`.
"""

import pytest

from tests.ayudas import LATITUD, LONGITUD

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


# ------------------------------------------------------------------ un servicio de punta a punta
@pytest.fixture
def cliente_listo(sesion_de):
    """Un cliente que ya puede pedir: con nombre, DNI y una dirección guardada.

    http, usuario, direccion = cliente_listo()
    """
    from django.contrib.gis.geos import Point

    from apps.cuentas.models import Direccion

    def _crear(celular: str = "+51911111111", **campos):
        datos = {"nombre": "Chris Rojas", "documento": "41223344", "distrito": "Lince"}
        http, usuario = sesion_de(celular, **{**datos, **campos})
        direccion = Direccion.objects.create(
            usuario=usuario,
            direccion="Av. Arequipa 1234, dpto 502",
            ubicacion=Point(LONGITUD, LATITUD),
        )
        http.usuario = usuario
        return http, usuario, direccion

    return _crear


@pytest.fixture
def tecnico_listo(sesion_de):
    """Un técnico activo, creado directo en la base (sin pasar por el alta).

    http, tecnico = tecnico_listo("+51922222222", oficios=["gasfiteria"], nivel="pro")
    """
    from apps.solicitudes.models import Categoria
    from apps.tecnicos.models import Tecnico, TecnicoOficio

    def _crear(
        celular: str = "+51922222222",
        *,
        oficios=("gasfiteria",),
        distrito: str = "Lince",
        nivel: str = "base",
        estado: str = "activo",
        nombre: str = "Jorge Quispe",
    ):
        http, usuario = sesion_de(
            celular, rol="tecnico", nombre=nombre, documento="45871234", distrito=distrito
        )
        tecnico = Tecnico.objects.create(usuario=usuario, nivel=nivel, estado=estado, en_linea=True)
        for slug in oficios:
            TecnicoOficio.objects.create(
                tecnico=tecnico, categoria=Categoria.objects.get(slug=slug)
            )
        http.usuario = usuario
        return http, tecnico

    return _crear


@pytest.fixture
def ops_http(sesion_de):
    """Cliente HTTP con sesión de Operaciones."""
    http, usuario = sesion_de("+51900000009", rol="ops", nombre="Olga de Operaciones")
    http.usuario = usuario
    return http


@pytest.fixture
def pedir(cliente_listo):
    """Publica una solicitud por la API y devuelve su JSON.

    http, solicitud = pedir()                      # con un cliente nuevo
    _, otra = pedir(http=http, detalle="Otra")     # con el mismo cliente
    """
    clientes = {}

    def _pedir(*, http=None, celular: str = "+51911111111", **cambios):
        if http is None:
            if celular not in clientes:
                clientes[celular] = cliente_listo(celular)
            http, _, direccion = clientes[celular]
        else:
            direccion = http.usuario.direcciones.first()
        datos = {
            "categoria": "gasfiteria",
            "detalle": "Fuga de agua bajo el lavadero de la cocina",
            "direccion_id": str(direccion.id),
            **cambios,
        }
        respuesta = http.post("/api/v1/solicitudes", datos, format="multipart")
        assert respuesta.status_code == 201, respuesta.json()
        return http, respuesta.json()

    return _pedir


@pytest.fixture
def asignar(pedir, tecnico_listo):
    """Deja una solicitud ya asignada: un técnico ofertó y el cliente lo eligió.

        cliente, tecnico, solicitud = asignar()
    El `solicitud` que devuelve es el JSON que ve el cliente, con su código de llegada.
    """

    def _asignar(*, neto: int = 10_000, nivel: str = "base", **cambios):
        cliente, solicitud = pedir(**cambios)
        tecnico, _ = tecnico_listo(nivel=nivel)
        oferta = tecnico.post(
            f"/api/v1/solicitudes/{solicitud['id']}/ofertas", {"neto": neto, "llegada_min": 30}
        )
        assert oferta.status_code == 201, oferta.json()
        elegida = cliente.post(f"/api/v1/ofertas/{oferta.json()['id']}/elegir")
        assert elegida.status_code == 200, elegida.json()
        return cliente, tecnico, cliente.get(f"/api/v1/solicitudes/{solicitud['id']}").json()

    return _asignar
