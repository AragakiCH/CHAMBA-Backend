"""Pruebas del servicio en curso: del match a la confirmación, con el técnico en campo."""

import pytest
from django.test import override_settings

from apps.ofertas.models import Ampliacion
from apps.solicitudes.models import Solicitud, SolicitudEvento, SolicitudFoto
from tests.ayudas import PDF, a_metros_al_norte, foto

pytestmark = pytest.mark.django_db

EN_LA_PUERTA = a_metros_al_norte(40)
A_TRES_CUADRAS = a_metros_al_norte(300)


def accion(http, solicitud, nombre: str, datos: dict | None = None, formato: str = "json"):
    return http.post(f"/api/v1/solicitudes/{solicitud['id']}/{nombre}", datos or {}, format=formato)


def estado_de(solicitud) -> str:
    return Solicitud.objects.get(id=solicitud["id"]).estado


@pytest.fixture
def en_la_puerta(asignar):
    """Un servicio con el técnico ya en el domicilio: estado `llego`."""

    def _llegar(**cambios):
        cliente, tecnico, solicitud = asignar(**cambios)
        assert accion(tecnico, solicitud, "salir").status_code == 200
        assert accion(tecnico, solicitud, "llegar", EN_LA_PUERTA).status_code == 200
        return cliente, tecnico, solicitud

    return _llegar


@pytest.fixture
def trabajando(en_la_puerta):
    """Un servicio con el técnico ya trabajando: estado `en_trabajo`."""

    def _iniciar(**cambios):
        cliente, tecnico, solicitud = en_la_puerta(**cambios)
        assert (
            accion(tecnico, solicitud, "iniciar", {"codigo": solicitud["codigo"]}).status_code
            == 200
        )
        return cliente, tecnico, solicitud

    return _iniciar


def subir_foto(tecnico, solicitud, momento: str, archivo=None):
    datos = {"momento": momento, "archivo": archivo or foto()}
    return accion(tecnico, solicitud, "fotos", datos, formato="multipart")


def pedir_ampliacion(tecnico, solicitud, **cambios):
    datos = {"concepto": "Cambiar la llave de paso", "neto": 5_000, **cambios}
    return accion(tecnico, solicitud, "ampliaciones", datos)


def responder(cliente, ampliacion: dict, *, aprobada: bool):
    return cliente.post(
        f"/api/v1/ampliaciones/{ampliacion['id']}/respuesta", {"aprobada": aprobada}, format="json"
    )


# ------------------------------------------------------------------ lo que ve el técnico asignado
def test_tras_el_match_el_tecnico_ve_direccion_y_telefono_pero_nunca_el_codigo(asignar):
    _, tecnico, solicitud = asignar()

    (trabajo,) = tecnico.get("/api/v1/trabajos").json()

    assert trabajo == tecnico.get(f"/api/v1/trabajos/{solicitud['id']}").json()
    assert trabajo["estado"] == "asignada"
    assert trabajo["direccion"] == "Av. Arequipa 1234, dpto 502"
    assert (trabajo["latitud"], trabajo["longitud"]) == (-12.085, -77.036)
    assert trabajo["cliente"] == {"nombre": "Chris Rojas", "celular": "+51911111111"}
    assert trabajo["neto"] == 10_000
    assert trabajo["total"]["total"] == 12_360
    assert trabajo["acciones"] == ["cancelar", "salir"]
    assert "codigo" not in trabajo
    assert solicitud["codigo"] not in str(trabajo)


def test_mis_trabajos_se_filtran_por_estado(asignar):
    _, tecnico, _ = asignar()
    assert len(tecnico.get("/api/v1/trabajos", {"estado": "asignada"}).json()) == 1
    assert tecnico.get("/api/v1/trabajos", {"estado": "terminado"}).json() == []


def test_un_tecnico_no_ve_ni_toca_el_trabajo_de_otro(asignar, tecnico_listo):
    _, _, solicitud = asignar()
    otro, _ = tecnico_listo("+51922222223")

    assert otro.get("/api/v1/trabajos").json() == []
    assert otro.get(f"/api/v1/trabajos/{solicitud['id']}").status_code == 404
    for nombre, datos in (("salir", {}), ("llegar", EN_LA_PUERTA), ("terminar", {})):
        respuesta = accion(otro, solicitud, nombre, datos)
        assert respuesta.status_code == 404
        assert respuesta.json()["codigo"] == "solicitud_no_encontrada"
    assert estado_de(solicitud) == "asignada"


def test_las_acciones_del_trabajo_son_del_tecnico(asignar):
    cliente, _, solicitud = asignar()
    for nombre in ("salir", "llegar", "iniciar", "terminar", "fotos", "ampliaciones"):
        assert accion(cliente, solicitud, nombre).status_code == 403


# ------------------------------------------------------------------ en camino y llegada
def test_el_tecnico_sale_y_llega_al_domicilio(asignar):
    _, tecnico, solicitud = asignar()

    en_camino = accion(tecnico, solicitud, "salir")
    assert en_camino.status_code == 200
    assert en_camino.json()["estado"] == "en_camino"
    assert en_camino.json()["acciones"] == ["cancelar", "llegar"]

    llego = accion(tecnico, solicitud, "llegar", EN_LA_PUERTA)
    assert llego.status_code == 200
    assert llego.json()["estado"] == "llego"

    # El punto donde marcó la llegada es la única posición que queda guardada.
    evento = SolicitudEvento.objects.filter(solicitud_id=solicitud["id"]).last()
    assert (evento.de_estado, evento.a_estado) == ("en_camino", "llego")
    assert evento.metadata["latitud"] == EN_LA_PUERTA["latitud"]
    assert evento.metadata["distancia_m"] == 40


def test_no_marca_la_llegada_si_esta_lejos_del_domicilio(asignar):
    _, tecnico, solicitud = asignar()
    accion(tecnico, solicitud, "salir")

    respuesta = accion(tecnico, solicitud, "llegar", A_TRES_CUADRAS)

    assert respuesta.status_code == 422
    cuerpo = respuesta.json()
    assert cuerpo["codigo"] == "fuera_del_domicilio"
    assert cuerpo["detalles"] == {"distancia_m": 300, "radio_m": 100}
    assert estado_de(solicitud) == "en_camino"


def test_los_pasos_van_en_orden(asignar):
    _, tecnico, solicitud = asignar()
    for nombre, datos in (
        ("llegar", EN_LA_PUERTA),  # todavía no salió
        ("iniciar", {"codigo": solicitud["codigo"]}),
        ("terminar", {}),
    ):
        respuesta = accion(tecnico, solicitud, nombre, datos)
        assert respuesta.status_code == 409
        assert respuesta.json()["codigo"] == "transicion_invalida"
    assert estado_de(solicitud) == "asignada"


# ------------------------------------------------------------------ código de llegada
def test_con_el_codigo_del_cliente_empieza_el_trabajo(en_la_puerta):
    _, tecnico, solicitud = en_la_puerta()
    codigo = solicitud["codigo"]

    # Se acepta también como lo dictan en voz alta: "48 21".
    respuesta = accion(tecnico, solicitud, "iniciar", {"codigo": f"{codigo[:2]} {codigo[2:]}"})

    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "en_trabajo"
    assert respuesta.json()["acciones"] == ["ampliar", "cancelar", "terminar"]


def test_un_codigo_errado_cuenta_un_intento_y_no_inicia(en_la_puerta):
    _, tecnico, solicitud = en_la_puerta()
    errado = "0000" if solicitud["codigo"] != "0000" else "1111"

    respuesta = accion(tecnico, solicitud, "iniciar", {"codigo": errado})

    assert respuesta.status_code == 422
    cuerpo = respuesta.json()
    assert cuerpo["codigo"] == "codigo_incorrecto"
    assert cuerpo["detalles"] == {"intentos_restantes": 4}
    guardada = Solicitud.objects.get(id=solicitud["id"])
    assert (guardada.estado, guardada.codigo_intentos) == ("llego", 1)
    # Con el correcto todavía puede entrar.
    assert accion(tecnico, solicitud, "iniciar", {"codigo": solicitud["codigo"]}).status_code == 200


def test_al_quinto_fallo_el_codigo_se_bloquea(en_la_puerta):
    _, tecnico, solicitud = en_la_puerta()
    errado = "0000" if solicitud["codigo"] != "0000" else "1111"
    for restantes in (4, 3, 2, 1, 0):
        respuesta = accion(tecnico, solicitud, "iniciar", {"codigo": errado})
        assert respuesta.json()["detalles"] == {"intentos_restantes": restantes}

    # Ya ni el código correcto sirve: nadie puede probar combinaciones.
    respuesta = accion(tecnico, solicitud, "iniciar", {"codigo": solicitud["codigo"]})
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "codigo_bloqueado"
    assert estado_de(solicitud) == "llego"


# ------------------------------------------------------------------ fotos del trabajo
def test_el_tecnico_sube_las_fotos_del_antes_y_del_despues(trabajando):
    cliente, tecnico, solicitud = trabajando()

    antes = subir_foto(tecnico, solicitud, "antes")
    despues = subir_foto(tecnico, solicitud, "despues")

    assert (antes.status_code, despues.status_code) == (201, 201)
    assert antes.json()["momento"] == "antes"
    momentos = [
        f["momento"] for f in cliente.get(f"/api/v1/solicitudes/{solicitud['id']}").json()["fotos"]
    ]
    assert momentos == ["antes", "despues"]
    # Las ven el cliente y el técnico asignado.
    assert cliente.get(despues.json()["url"]).status_code == 200
    assert tecnico.get(despues.json()["url"]).status_code == 200


def test_cada_foto_en_su_momento(en_la_puerta):
    _, tecnico, solicitud = en_la_puerta()
    assert subir_foto(tecnico, solicitud, "antes").status_code == 201  # ya llegó
    respuesta = subir_foto(tecnico, solicitud, "despues")  # todavía no empieza
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "foto_no_permitida"


def test_fotos_del_trabajo_que_no_se_aceptan(trabajando):
    _, tecnico, solicitud = trabajando()
    assert subir_foto(tecnico, solicitud, "problema").status_code == 400  # esa es del cliente
    assert subir_foto(tecnico, solicitud, "despues", foto("a.pdf", PDF)).status_code == 422
    assert not SolicitudFoto.objects.filter(solicitud_id=solicitud["id"]).exists()


# ------------------------------------------------------------------ ampliaciones
def test_el_tecnico_pide_una_ampliacion_y_el_cliente_la_aprueba(trabajando):
    cliente, tecnico, solicitud = trabajando()

    pedida = pedir_ampliacion(tecnico, solicitud)

    assert pedida.status_code == 201
    assert pedida.json()["estado"] == "pendiente"
    (pendiente,) = cliente.get(f"/api/v1/solicitudes/{solicitud['id']}").json()["ampliaciones"]
    assert pendiente == {
        "id": pedida.json()["id"],
        "concepto": "Cambiar la llave de paso",
        "neto": 5_000,
        "total_cliente": 6_180,  # S/ 50 más su comisión e IGV
        "estado": "pendiente",
    }

    respuesta = responder(cliente, pedida.json(), aprobada=True)

    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "aprobada"
    total = cliente.get(f"/api/v1/solicitudes/{solicitud['id']}").json()["total"]
    assert total == {
        "neto": 15_000,
        "ampliaciones_neto": 5_000,
        "tarifa": 3_000,
        "fiscal": 0,
        "igv": 540,
        "total": 18_540,
    }
    # El técnico ve el mismo total, y lo acordado al inicio sigue siendo S/ 100.
    trabajo = tecnico.get(f"/api/v1/trabajos/{solicitud['id']}").json()
    assert (trabajo["neto"], trabajo["total"]["total"]) == (10_000, 18_540)


def test_una_ampliacion_rechazada_no_cambia_el_total(trabajando):
    cliente, tecnico, solicitud = trabajando()
    pedida = pedir_ampliacion(tecnico, solicitud).json()

    assert responder(cliente, pedida, aprobada=False).json()["estado"] == "rechazada"

    cuerpo = cliente.get(f"/api/v1/solicitudes/{solicitud['id']}").json()
    assert cuerpo["total"]["total"] == 12_360
    assert cuerpo["ampliaciones"][0]["estado"] == "rechazada"


def test_la_ampliacion_queda_en_el_historial_sin_cambiar_el_estado(trabajando):
    _, tecnico, solicitud = trabajando()
    pedida = pedir_ampliacion(tecnico, solicitud).json()
    evento = SolicitudEvento.objects.filter(solicitud_id=solicitud["id"]).last()
    assert (evento.de_estado, evento.a_estado) == ("en_trabajo", "en_trabajo")
    assert evento.metadata == {"ampliacion": pedida["id"], "neto": 5_000}


def test_solo_una_ampliacion_pendiente_a_la_vez(trabajando):
    cliente, tecnico, solicitud = trabajando()
    primera = pedir_ampliacion(tecnico, solicitud).json()

    respuesta = pedir_ampliacion(tecnico, solicitud, concepto="Otra cosa")
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "ampliacion_pendiente"

    responder(cliente, primera, aprobada=True)
    assert pedir_ampliacion(tecnico, solicitud, concepto="Otra cosa").status_code == 201


def test_una_ampliacion_se_responde_una_sola_vez(trabajando):
    cliente, tecnico, solicitud = trabajando()
    pedida = pedir_ampliacion(tecnico, solicitud).json()
    responder(cliente, pedida, aprobada=True)
    respuesta = responder(cliente, pedida, aprobada=False)
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "ampliacion_ya_respondida"
    assert Ampliacion.objects.get(id=pedida["id"]).estado == "aprobada"


@pytest.mark.parametrize(
    ("cambios", "estado_http"),
    [({"neto": 0}, 422), ({"neto": 500}, 422), ({"concepto": "   "}, 400)],
)
def test_ampliaciones_que_no_cumplen_las_reglas(trabajando, cambios, estado_http):
    _, tecnico, solicitud = trabajando()
    assert pedir_ampliacion(tecnico, solicitud, **cambios).status_code == estado_http
    assert not Ampliacion.objects.exists()


def test_la_ampliacion_solo_se_pide_trabajando(en_la_puerta):
    _, tecnico, solicitud = en_la_puerta()
    respuesta = pedir_ampliacion(tecnico, solicitud)
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "transicion_invalida"


def test_solo_el_cliente_dueño_responde_la_ampliacion(trabajando, cliente_listo):
    _, tecnico, solicitud = trabajando()
    pedida = pedir_ampliacion(tecnico, solicitud).json()
    otro, _, _ = cliente_listo("+51933333333")
    assert responder(otro, pedida, aprobada=True).status_code == 404
    assert responder(tecnico, pedida, aprobada=True).status_code == 403
    assert Ampliacion.objects.get(id=pedida["id"]).estado == "pendiente"


# ------------------------------------------------------------------ terminar
def test_sin_la_foto_del_despues_no_se_termina(trabajando):
    _, tecnico, solicitud = trabajando()
    subir_foto(tecnico, solicitud, "antes")
    respuesta = accion(tecnico, solicitud, "terminar")
    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == "faltan_fotos_de_cierre"
    assert estado_de(solicitud) == "en_trabajo"


def test_con_una_ampliacion_sin_responder_no_se_termina(trabajando):
    cliente, tecnico, solicitud = trabajando()
    subir_foto(tecnico, solicitud, "despues")
    pedida = pedir_ampliacion(tecnico, solicitud).json()

    respuesta = accion(tecnico, solicitud, "terminar")
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "ampliacion_pendiente"

    responder(cliente, pedida, aprobada=False)
    assert accion(tecnico, solicitud, "terminar").json()["estado"] == "terminado"


# ------------------------------------------------------------------ el recorrido completo
def test_un_servicio_de_punta_a_punta(trabajando):
    cliente, tecnico, solicitud = trabajando()
    subir_foto(tecnico, solicitud, "despues")
    responder(cliente, pedir_ampliacion(tecnico, solicitud).json(), aprobada=True)

    terminado = accion(tecnico, solicitud, "terminar")
    assert terminado.json()["estado"] == "terminado"
    assert terminado.json()["acciones"] == []  # al técnico ya no le queda nada por hacer
    visto = cliente.get(f"/api/v1/solicitudes/{solicitud['id']}").json()
    assert visto["acciones"] == ["confirmar", "disputar"]

    confirmado = accion(cliente, solicitud, "pago-simulado")

    assert confirmado.status_code == 200
    cuerpo = confirmado.json()
    assert cuerpo["estado"] == "confirmado"
    assert cuerpo["total"]["total"] == 18_540
    assert cuerpo["acciones"] == []

    eventos = SolicitudEvento.objects.filter(solicitud_id=solicitud["id"])
    assert [(e.de_estado, e.a_estado) for e in eventos] == [
        ("", "publicada"),
        ("publicada", "con_ofertas"),
        ("con_ofertas", "asignada"),
        ("asignada", "en_camino"),
        ("en_camino", "llego"),
        ("llego", "en_trabajo"),
        ("en_trabajo", "en_trabajo"),  # la ampliación
        ("en_trabajo", "terminado"),
        ("terminado", "confirmado"),
    ]
    assert eventos.last().actor == cliente.usuario
    assert eventos.last().metadata == {"pago": "simulado"}
    # Cerrado el servicio, el técnico conserva el trabajo en su historial.
    assert (
        tecnico.get("/api/v1/trabajos", {"estado": "confirmado"}).json()[0]["id"] == solicitud["id"]
    )


def test_el_pago_simulado_solo_existe_en_desarrollo(trabajando):
    cliente, tecnico, solicitud = trabajando()
    subir_foto(tecnico, solicitud, "despues")
    accion(tecnico, solicitud, "terminar")

    with override_settings(PAGOS_SIMULADOS=False):  # así queda en producción
        respuesta = accion(cliente, solicitud, "pago-simulado")

    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "pago_requerido"
    assert estado_de(solicitud) == "terminado"


def test_no_se_confirma_un_servicio_que_no_ha_terminado(trabajando, cliente_listo):
    cliente, tecnico, solicitud = trabajando()
    respuesta = accion(cliente, solicitud, "pago-simulado")
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "transicion_invalida"

    otro, _, _ = cliente_listo("+51933333333")
    assert accion(otro, solicitud, "pago-simulado").status_code == 404
    assert accion(tecnico, solicitud, "pago-simulado").status_code == 403


# ------------------------------------------------------------------ cancelar con técnico asignado
def test_el_tecnico_cancela_despues_del_match_y_queda_anotado(asignar):
    cliente, tecnico, solicitud = asignar()
    accion(tecnico, solicitud, "salir")

    respuesta = accion(tecnico, solicitud, "cancelar", {"motivo": "Se me malogró la moto"})

    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "cancelada"
    evento = SolicitudEvento.objects.filter(solicitud_id=solicitud["id"]).last()
    assert evento.metadata == {
        "motivo": "Se me malogró la moto",
        "tras_match": True,  # baja su cumplimiento
        "cancelo": "tecnico",
    }
    assert cliente.get(f"/api/v1/solicitudes/{solicitud['id']}").json()["estado"] == "cancelada"


def test_un_trabajo_terminado_ya_no_se_cancela(trabajando):
    cliente, tecnico, solicitud = trabajando()
    subir_foto(tecnico, solicitud, "despues")
    accion(tecnico, solicitud, "terminar")
    for quien in (cliente, tecnico):
        respuesta = accion(quien, solicitud, "cancelar")
        assert respuesta.status_code == 409
        assert respuesta.json()["codigo"] == "transicion_invalida"


def test_al_cancelar_se_cierra_la_ampliacion_que_quedo_sin_responder(trabajando):
    cliente, tecnico, solicitud = trabajando()
    pedida = pedir_ampliacion(tecnico, solicitud).json()
    accion(cliente, solicitud, "cancelar")
    assert Ampliacion.objects.get(id=pedida["id"]).estado == "rechazada"


# ------------------------------------------------------------------ Django Admin
@pytest.fixture
def admin_http(client):
    from apps.cuentas.models import Usuario

    usuario = Usuario.objects.create_superuser("+51900000008", "clave-de-pruebas-123")
    client.force_login(usuario)
    client.usuario = usuario
    return client


def test_las_pantallas_del_admin_abren_y_no_muestran_el_codigo(admin_http, trabajando):
    cliente, tecnico, solicitud = trabajando()
    subir_foto(tecnico, solicitud, "antes")
    pedida = pedir_ampliacion(tecnico, solicitud).json()
    oferta = Solicitud.objects.get(id=solicitud["id"]).ofertas.first()

    for ruta in (
        "/admin/solicitudes/solicitud/",
        f"/admin/solicitudes/solicitud/{solicitud['id']}/change/",
        "/admin/ofertas/oferta/",
        f"/admin/ofertas/oferta/{oferta.id}/change/",
        "/admin/ofertas/ampliacion/",
        f"/admin/ofertas/ampliacion/{pedida['id']}/change/",
    ):
        assert admin_http.get(ruta).status_code == 200, ruta

    ficha = admin_http.get(
        f"/admin/solicitudes/solicitud/{solicitud['id']}/change/"
    ).content.decode()
    assert "Fuga de agua bajo el lavadero" in ficha  # el detalle, en sus versiones
    assert "en_trabajo" in ficha  # su historial de eventos
    assert f">{solicitud['codigo']}<" not in ficha  # el código es solo del cliente


def test_operaciones_cancela_desde_el_admin_con_las_mismas_reglas(admin_http, pedir, trabajando):
    _, abierta = pedir(celular="+51933333333")
    cliente, tecnico, terminada = trabajando()
    subir_foto(tecnico, terminada, "despues")
    accion(tecnico, terminada, "terminar")

    respuesta = admin_http.post(
        "/admin/solicitudes/solicitud/",
        {"action": "cancelar", "_selected_action": [abierta["id"], terminada["id"]]},
        follow=True,
    )

    mensajes = [str(m) for m in respuesta.context["messages"]]
    assert any("1 canceladas" in m for m in mensajes)
    assert any("no admite la acción" in m for m in mensajes)  # la terminada no se cancela
    assert estado_de(abierta) == "cancelada"
    assert estado_de(terminada) == "terminado"
