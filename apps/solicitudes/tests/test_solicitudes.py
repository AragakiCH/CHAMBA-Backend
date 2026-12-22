"""Pruebas de lo que hace el cliente con su solicitud: pedir, ver, actualizar y cancelar."""

import pytest

from apps.comun.almacenes import almacen_privado
from apps.precios import services as precios
from apps.solicitudes.models import Solicitud, SolicitudEvento, SolicitudFoto, SolicitudVersion
from tests.ayudas import JPG, PDF, PNG, foto

pytestmark = pytest.mark.django_db

SOLICITUDES = "/api/v1/solicitudes"


def datos(direccion, **cambios) -> dict:
    return {
        "categoria": "gasfiteria",
        "detalle": "Fuga de agua bajo el lavadero de la cocina",
        "direccion_id": str(direccion.id),
        **cambios,
    }


# ------------------------------------------------------------------ pedir
def test_el_cliente_publica_una_solicitud(cliente_listo):
    http, usuario, direccion = cliente_listo()
    respuesta = http.post(SOLICITUDES, datos(direccion, consent_fotos=True), format="json")

    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert cuerpo["estado"] == "publicada"
    assert cuerpo["version"] == 1
    assert cuerpo["categoria"] == "gasfiteria"
    assert cuerpo["detalle"] == "Fuga de agua bajo el lavadero de la cocina"
    assert cuerpo["ventana"] == "lo antes posible"  # no dijo para cuándo
    assert cuerpo["distrito"] == "Lince"  # el de su perfil
    assert cuerpo["direccion"] == "Av. Arequipa 1234, dpto 502"
    assert (cuerpo["latitud"], cuerpo["longitud"]) == (-12.085, -77.036)
    assert cuerpo["consent_fotos"] is True
    assert cuerpo["aclaraciones"] == []
    assert cuerpo["fotos"] == []
    assert cuerpo["ofertas_en_subasta"] == 0
    # Todavía no hay técnico, ni precio, ni código de llegada.
    assert cuerpo["tecnico"] is None
    assert cuerpo["total"] is None
    assert cuerpo["codigo"] == ""
    assert cuerpo["ampliaciones"] == []
    assert cuerpo["acciones"] == ["cancelar"]

    solicitud = Solicitud.objects.get(id=cuerpo["id"])
    assert solicitud.cliente == usuario
    assert solicitud.modo == "b2c"
    assert solicitud.parametros_version == 1
    assert solicitud.neto is None


def test_publicar_deja_la_version_1_y_el_primer_evento(pedir):
    http, solicitud = pedir()
    (version,) = SolicitudVersion.objects.filter(solicitud_id=solicitud["id"])
    assert (version.version, version.detalle, version.aclaracion) == (
        1,
        "Fuga de agua bajo el lavadero de la cocina",
        "",
    )
    (evento,) = SolicitudEvento.objects.filter(solicitud_id=solicitud["id"])
    assert (evento.de_estado, evento.a_estado, evento.actor) == ("", "publicada", http.usuario)


def test_la_solicitud_guarda_con_que_parametros_se_publico(pedir, ops_http):
    precios.editar_parametros(cambios={"markup_base": "0.25"}, editado_por=ops_http.usuario)
    _, solicitud = pedir()
    assert Solicitud.objects.get(id=solicitud["id"]).parametros_version == 2


def test_la_direccion_se_copia_y_no_cambia_si_el_cliente_la_edita(cliente_listo):
    http, _, direccion = cliente_listo()
    solicitud = http.post(SOLICITUDES, datos(direccion), format="json").json()
    direccion.direccion = "Otra calle 999"
    direccion.save()
    assert (
        http.get(f"{SOLICITUDES}/{solicitud['id']}").json()["direccion"].startswith("Av. Arequipa")
    )


def test_se_puede_indicar_la_ventana_y_otro_distrito(cliente_listo):
    http, _, direccion = cliente_listo()
    cuerpo = http.post(
        SOLICITUDES,
        datos(direccion, ventana="jue 15 · Mañana (8-12)", distrito="  Jesús   María "),
        format="json",
    ).json()
    assert cuerpo["ventana"] == "jue 15 · Mañana (8-12)"
    assert cuerpo["distrito"] == "Jesús María"


def test_publicar_con_fotos_del_problema(cliente_listo):
    http, _, direccion = cliente_listo()
    envio = datos(direccion, fotos=[foto("a.jpg"), foto("b.png", PNG)])
    respuesta = http.post(SOLICITUDES, envio, format="multipart")

    assert respuesta.status_code == 201
    fotos = respuesta.json()["fotos"]
    assert [f["momento"] for f in fotos] == ["problema", "problema"]
    guardada = SolicitudFoto.objects.get(id=fotos[0]["id"])
    # El nombre guardado no viene del usuario, y el archivo queda en el almacén privado.
    assert guardada.archivo.name.startswith(f"solicitudes/{respuesta.json()['id']}/problema-")
    assert almacen_privado().open(guardada.archivo.name).read() == JPG
    # La dirección de la foto es un endpoint con sesión, no un archivo público.
    assert fotos[0]["url"] == f"http://testserver{SOLICITUDES}/fotos/{guardada.id}/archivo"
    assert http.get(fotos[0]["url"]).status_code == 200


# ------------------------------------------------------------------ lo que impide pedir
def test_sin_nombre_y_dni_no_se_puede_pedir(sesion_de, cliente_listo):
    _, _, direccion = cliente_listo()
    nuevo, _ = sesion_de("+51933333333")  # recién ingresó: perfil vacío
    respuesta = nuevo.post(SOLICITUDES, datos(direccion), format="json")
    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == "perfil_incompleto"


@pytest.mark.parametrize(
    ("cambios", "estado_http", "codigo"),
    [
        ({"categoria": "astrologia"}, 422, "categoria_desconocida"),
        ({"detalle": "   "}, 400, "validacion"),
        ({"detalle": "Fuga en la cocina, llámame al 987654321"}, 422, "contacto_no_permitido"),
        ({"detalle": "Escríbeme por WhatsApp y te cuento"}, 422, "contacto_no_permitido"),
        ({"direccion_id": "0b0e7a52-5b0e-4a1f-9d57-0d6a3f0c9f11"}, 404, "direccion_no_encontrada"),
    ],
)
def test_pedidos_que_no_cumplen_las_reglas(cliente_listo, cambios, estado_http, codigo):
    http, _, direccion = cliente_listo()
    respuesta = http.post(SOLICITUDES, datos(direccion, **cambios), format="json")
    assert respuesta.status_code == estado_http
    assert respuesta.json()["codigo"] == codigo
    assert not Solicitud.objects.exists()


def test_no_se_pide_con_la_direccion_de_otro(cliente_listo):
    _, _, direccion_ajena = cliente_listo("+51911111111")
    http, _, _ = cliente_listo("+51933333333")
    respuesta = http.post(SOLICITUDES, datos(direccion_ajena), format="json")
    assert respuesta.status_code == 404
    assert respuesta.json()["codigo"] == "direccion_no_encontrada"


def test_hace_falta_un_distrito(cliente_listo):
    http, _, direccion = cliente_listo(distrito="")
    respuesta = http.post(SOLICITUDES, datos(direccion), format="json")
    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == "distrito_requerido"
    assert (
        http.post(SOLICITUDES, datos(direccion, distrito="Lince"), format="json").status_code == 201
    )


def test_las_fotos_son_imagenes_y_no_mas_de_cinco(cliente_listo):
    http, _, direccion = cliente_listo()
    con_pdf = http.post(
        SOLICITUDES, datos(direccion, fotos=[foto("a.pdf", PDF)]), format="multipart"
    )
    assert con_pdf.status_code == 422
    assert con_pdf.json()["codigo"] == "archivo_invalido"

    seis = [foto(f"{n}.jpg") for n in range(6)]
    demasiadas = http.post(SOLICITUDES, datos(direccion, fotos=seis), format="multipart")
    assert demasiadas.status_code == 422
    assert demasiadas.json()["codigo"] == "demasiadas_fotos"
    assert not Solicitud.objects.exists()


@pytest.mark.parametrize("rol", ["tecnico", "ops", "admin_b2b"])
def test_solo_un_cliente_pide(sesion_de, cliente_listo, cliente_http, rol):
    _, _, direccion = cliente_listo()
    otro, _ = sesion_de("+51933333333", rol=rol)
    assert otro.post(SOLICITUDES, datos(direccion), format="json").status_code == 403
    assert cliente_http.post(SOLICITUDES, datos(direccion), format="json").status_code == 401


# ------------------------------------------------------------------ ver
def test_el_cliente_ve_sus_solicitudes_de_la_mas_nueva_a_la_mas_antigua(pedir):
    http, primera = pedir()
    _, segunda = pedir(http=http, categoria="electricidad", detalle="No hay luz en la sala")
    lista = http.get(SOLICITUDES).json()
    assert [s["id"] for s in lista] == [segunda["id"], primera["id"]]
    assert http.get(SOLICITUDES, {"estado": "asignada"}).json() == []
    assert len(http.get(SOLICITUDES, {"estado": "publicada"}).json()) == 2


def test_un_cliente_no_ve_la_solicitud_de_otro(pedir, cliente_listo):
    _, solicitud = pedir()
    otro, _, _ = cliente_listo("+51933333333")
    respuesta = otro.get(f"{SOLICITUDES}/{solicitud['id']}")
    assert respuesta.status_code == 404
    assert respuesta.json()["codigo"] == "solicitud_no_encontrada"
    assert otro.get(SOLICITUDES).json() == []


def test_la_lista_hace_las_mismas_consultas_con_pocas_o_muchas_solicitudes(pedir):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    def consultas_al_listar(http, esperadas: int) -> int:
        with CaptureQueriesContext(connection) as consultas:
            assert len(http.get(SOLICITUDES).json()) == esperadas
        return len(consultas)

    http, _ = pedir()
    con_una = consultas_al_listar(http, 1)
    for n in range(4):
        pedir(http=http, detalle=f"Otro pedido número {n}")
    assert consultas_al_listar(http, 5) == con_una


# ------------------------------------------------------------------ actualizar
def test_actualizar_sube_la_version_sin_cambiar_el_estado(pedir):
    http, solicitud = pedir()
    respuesta = http.patch(
        f"{SOLICITUDES}/{solicitud['id']}",
        {"detalle": "La fuga es constante, tubería de PVC", "aclaracion": "Hay llave de paso"},
        format="json",
    )

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert (cuerpo["estado"], cuerpo["version"]) == ("publicada", 2)
    assert cuerpo["detalle"] == "La fuga es constante, tubería de PVC"
    assert cuerpo["aclaraciones"] == ["Hay llave de paso"]

    versiones = SolicitudVersion.objects.filter(solicitud_id=solicitud["id"]).order_by("version")
    assert [v.version for v in versiones] == [1, 2]
    assert versiones[0].detalle == "Fuga de agua bajo el lavadero de la cocina"  # la 1 no cambia
    # Actualizar no es un cambio de estado: no deja evento.
    assert SolicitudEvento.objects.filter(solicitud_id=solicitud["id"]).count() == 1


def test_cada_actualizacion_conserva_lo_que_no_se_toca(pedir):
    http, solicitud = pedir(ventana="hoy en la tarde")
    ruta = f"{SOLICITUDES}/{solicitud['id']}"
    http.patch(ruta, {"aclaracion": "El edificio tiene ascensor"}, format="json")
    cuerpo = http.patch(ruta, {"ventana": "mañana temprano"}, format="json").json()

    assert cuerpo["version"] == 3
    assert cuerpo["detalle"] == "Fuga de agua bajo el lavadero de la cocina"
    assert cuerpo["ventana"] == "mañana temprano"
    assert cuerpo["aclaraciones"] == ["El edificio tiene ascensor"]


def test_agregar_fotos_tambien_es_una_actualizacion(pedir):
    http, solicitud = pedir()
    respuesta = http.patch(
        f"{SOLICITUDES}/{solicitud['id']}", {"fotos": [foto(), foto()]}, format="multipart"
    )
    assert respuesta.status_code == 200
    assert respuesta.json()["version"] == 2
    assert len(respuesta.json()["fotos"]) == 2


@pytest.mark.parametrize(
    "cambios",
    [
        {},
        {"detalle": "Fuga de agua bajo el lavadero de la cocina"},  # lo mismo que ya decía
        {"ventana": "lo antes posible"},
        {"aclaracion": "   "},
    ],
)
def test_si_nada_cambia_no_hay_version_nueva(pedir, cambios):
    http, solicitud = pedir()
    respuesta = http.patch(f"{SOLICITUDES}/{solicitud['id']}", cambios, format="json")
    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == "sin_cambios"
    assert Solicitud.objects.get(id=solicitud["id"]).version == 1


def test_la_aclaracion_tampoco_lleva_datos_de_contacto(pedir):
    http, solicitud = pedir()
    respuesta = http.patch(
        f"{SOLICITUDES}/{solicitud['id']}", {"aclaracion": "Mi wsp es 987654321"}, format="json"
    )
    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == "contacto_no_permitido"


def test_con_tecnico_asignado_ya_no_se_actualiza(asignar):
    cliente, _, solicitud = asignar()
    respuesta = cliente.patch(
        f"{SOLICITUDES}/{solicitud['id']}", {"detalle": "Cambié de idea"}, format="json"
    )
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "solicitud_no_editable"
    assert respuesta.json()["detalles"] == {"estado": "asignada"}


def test_un_cliente_no_actualiza_la_solicitud_de_otro(pedir, cliente_listo):
    _, solicitud = pedir()
    otro, _, _ = cliente_listo("+51933333333")
    respuesta = otro.patch(f"{SOLICITUDES}/{solicitud['id']}", {"detalle": "Mía"}, format="json")
    assert respuesta.status_code == 404
    assert Solicitud.objects.get(id=solicitud["id"]).version == 1


# ------------------------------------------------------------------ cancelar
def test_el_cliente_cancela_antes_del_match(pedir):
    http, solicitud = pedir()
    respuesta = http.post(f"{SOLICITUDES}/{solicitud['id']}/cancelar", {"motivo": "Ya lo resolví"})

    assert respuesta.status_code == 200
    assert respuesta.json() == {"id": solicitud["id"], "estado": "cancelada"}
    evento = SolicitudEvento.objects.filter(solicitud_id=solicitud["id"]).last()
    assert (evento.de_estado, evento.a_estado) == ("publicada", "cancelada")
    assert evento.metadata == {"motivo": "Ya lo resolví", "tras_match": False, "cancelo": "cliente"}
    assert http.get(f"{SOLICITUDES}/{solicitud['id']}").json()["acciones"] == []


def test_cancelar_despues_del_match_queda_anotado(asignar):
    cliente, _, solicitud = asignar()
    cliente.post(f"{SOLICITUDES}/{solicitud['id']}/cancelar")
    evento = SolicitudEvento.objects.filter(solicitud_id=solicitud["id"]).last()
    assert evento.metadata["tras_match"] is True  # cuenta como señal de fuga


def test_una_solicitud_cancelada_no_se_cancela_otra_vez(pedir):
    http, solicitud = pedir()
    ruta = f"{SOLICITUDES}/{solicitud['id']}/cancelar"
    http.post(ruta)
    respuesta = http.post(ruta)
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "transicion_invalida"


def test_operaciones_cancela_cualquier_solicitud_y_queda_auditado(pedir, ops_http, rastro):
    _, solicitud = pedir()
    respuesta = ops_http.post(
        f"{SOLICITUDES}/{solicitud['id']}/cancelar", {"motivo": "Pedido duplicado"}
    )
    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "cancelada"
    (linea,) = rastro
    assert linea.startswith(f"solicitud.cancelar por={ops_http.usuario.id}")
    assert "motivo=Pedido duplicado" in linea


def test_quien_no_es_parte_no_cancela(pedir, cliente_listo, tecnico_listo):
    _, solicitud = pedir()
    ruta = f"{SOLICITUDES}/{solicitud['id']}/cancelar"
    otro_cliente, _, _ = cliente_listo("+51933333333")
    un_tecnico, _ = tecnico_listo()
    for quien in (otro_cliente, un_tecnico):
        assert quien.post(ruta).status_code == 404
    assert Solicitud.objects.get(id=solicitud["id"]).estado == "publicada"


# ------------------------------------------------------------------ fotos: quién las ve
def test_quien_ve_las_fotos_del_problema(
    pedir, cliente_listo, tecnico_listo, ops_http, cliente_http
):
    http, solicitud = pedir(fotos=[foto()])
    ruta = solicitud["fotos"][0]["url"]

    de_la_zona, _ = tecnico_listo("+51922222222")
    de_otro_oficio, _ = tecnico_listo("+51922222223", oficios=["pintura"])
    de_otro_distrito, _ = tecnico_listo("+51922222224", distrito="Miraflores")
    otro_cliente, _, _ = cliente_listo("+51933333333")

    assert http.get(ruta).status_code == 200  # su dueño
    assert ops_http.get(ruta).status_code == 200
    assert de_la_zona.get(ruta).status_code == 200  # puede cotizarla
    assert de_otro_oficio.get(ruta).status_code == 404
    assert de_otro_distrito.get(ruta).status_code == 404
    assert otro_cliente.get(ruta).status_code == 404
    assert cliente_http.get(ruta).status_code == 401


def test_tras_el_match_solo_el_tecnico_elegido_sigue_viendo_las_fotos(pedir, tecnico_listo):
    cliente, solicitud = pedir(fotos=[foto()])
    ruta = solicitud["fotos"][0]["url"]
    elegido, _ = tecnico_listo("+51922222222")
    descartado, _ = tecnico_listo("+51922222223")
    ofertas = [
        t.post(f"{SOLICITUDES}/{solicitud['id']}/ofertas", {"neto": 10_000, "llegada_min": 30})
        for t in (elegido, descartado)
    ]
    cliente.post(f"/api/v1/ofertas/{ofertas[0].json()['id']}/elegir")

    assert elegido.get(ruta).status_code == 200
    assert descartado.get(ruta).status_code == 404
