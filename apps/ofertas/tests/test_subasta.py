"""Pruebas de la subasta: el radar del técnico, ofertar, confirmar y elegir."""

import pytest

from apps.ofertas.models import Oferta
from apps.precios import services as precios
from apps.solicitudes.models import Solicitud, SolicitudEvento
from apps.tecnicos import services as servicios_de_tecnicos

pytestmark = pytest.mark.django_db

RADAR = "/api/v1/radar"
OFERTA = {"neto": 10_000, "llegada_min": 30, "mensaje": "Llevo repuesto."}


def ofertar(tecnico_http, solicitud, **cambios):
    return tecnico_http.post(
        f"/api/v1/solicitudes/{solicitud['id']}/ofertas", {**OFERTA, **cambios}, format="json"
    )


def estados_de(solicitud) -> list[str]:
    ofertas = Oferta.objects.filter(solicitud_id=solicitud["id"]).order_by("creado_en")
    return [oferta.estado for oferta in ofertas]


# ------------------------------------------------------------------ radar
def test_el_radar_muestra_lo_que_el_tecnico_puede_cotizar(pedir, tecnico_listo):
    cliente, de_gasfiteria = pedir()
    pedir(http=cliente, categoria="pintura", detalle="Pintar la sala")  # otro oficio
    pedir(http=cliente, distrito="Miraflores", detalle="Fuga en el baño")  # otro distrito
    tecnico, _ = tecnico_listo(oficios=["gasfiteria", "electricidad"])

    respuesta = tecnico.get(RADAR)

    assert respuesta.status_code == 200
    (item,) = respuesta.json()
    assert item["id"] == de_gasfiteria["id"]
    assert item["detalle"] == "Fuga de agua bajo el lavadero de la cocina"
    assert item["cliente"] == "Chris"  # solo el primer nombre
    assert item["distrito"] == "Lince"
    assert item["mi_oferta"] is None
    assert item["ofertas_en_subasta"] == 0


def test_antes_del_match_el_tecnico_no_ve_direccion_ni_telefono_ni_codigo(pedir, tecnico_listo):
    _, solicitud = pedir()
    tecnico, _ = tecnico_listo()
    for cuerpo in (tecnico.get(RADAR).json()[0], tecnico.get(f"{RADAR}/{solicitud['id']}").json()):
        assert set(cuerpo) == {
            "id",
            "categoria",
            "estado",
            "version",
            "detalle",
            "aclaraciones",
            "ventana",
            "distrito",
            "ofertas_en_subasta",
            "creado_en",
            "cliente",
            "fotos",
            "mi_oferta",
        }
        assert "Arequipa" not in str(cuerpo)
        assert "+51911111111" not in str(cuerpo)


def test_el_distrito_se_compara_sin_tildes_ni_mayusculas(pedir, tecnico_listo):
    pedir(distrito="Jesús María")
    tecnico, _ = tecnico_listo(distrito="jesus maria")
    assert len(tecnico.get(RADAR).json()) == 1


def test_el_radar_trae_mi_oferta_y_cuantas_hay(pedir, tecnico_listo):
    _, solicitud = pedir()
    yo, _ = tecnico_listo("+51922222222")
    otro, _ = tecnico_listo("+51922222223")
    ofertar(otro, solicitud, neto=12_000)
    mi_oferta = ofertar(yo, solicitud).json()

    (item,) = yo.get(RADAR).json()
    assert item["estado"] == "con_ofertas"
    assert item["ofertas_en_subasta"] == 2
    assert item["mi_oferta"] == {
        "id": mi_oferta["id"],
        "estado": "vigente",
        "neto": 10_000,
        "total_cliente": 12_360,
        "llegada_min": 30,
    }
    assert otro.get(RADAR).json()[0]["mi_oferta"]["neto"] == 12_000


def test_una_solicitud_asignada_sale_del_radar(asignar, tecnico_listo):
    _, _, solicitud = asignar()
    otro, _ = tecnico_listo("+51922222223")
    assert otro.get(RADAR).json() == []
    assert otro.get(f"{RADAR}/{solicitud['id']}").status_code == 404


def test_el_radar_es_para_tecnicos_activos(pedir, tecnico_listo, cliente_http):
    cliente, _ = pedir()
    en_revision, _ = tecnico_listo(estado="revision")
    respuesta = en_revision.get(RADAR)
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "tecnico_no_activo"
    assert cliente.get(RADAR).status_code == 403
    assert cliente_http.get(RADAR).status_code == 401


# ------------------------------------------------------------------ ofertar
def test_el_tecnico_oferta_y_el_total_del_cliente_queda_congelado(pedir, tecnico_listo):
    _, solicitud = pedir()
    tecnico_http, tecnico = tecnico_listo(nivel="pro")

    respuesta = ofertar(tecnico_http, solicitud)

    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert cuerpo["estado"] == "vigente"
    assert cuerpo["solicitud_id"] == solicitud["id"]
    assert cuerpo["version_solicitud"] == 1
    assert cuerpo["neto"] == 10_000
    # Nivel Pro: comisión 15 % = S/ 15 y su IGV S/ 2.70. El cliente ve S/ 117.70.
    assert cuerpo["total_cliente"] == 11_770
    assert (cuerpo["llegada_min"], cuerpo["mensaje"]) == (30, "Llevo repuesto.")
    oferta = Oferta.objects.get(id=cuerpo["id"])
    assert (oferta.tecnico, oferta.nivel) == (tecnico, "pro")


def test_la_primera_oferta_pasa_la_solicitud_a_con_ofertas(pedir, tecnico_listo):
    cliente, solicitud = pedir()
    primero, _ = tecnico_listo("+51922222222")
    segundo, _ = tecnico_listo("+51922222223")
    ofertar(primero, solicitud)
    ofertar(segundo, solicitud)

    assert cliente.get(f"/api/v1/solicitudes/{solicitud['id']}").json()["estado"] == "con_ofertas"
    eventos = SolicitudEvento.objects.filter(solicitud_id=solicitud["id"])
    # Un solo cambio de estado, y lo hizo el primero que ofertó.
    assert [(e.de_estado, e.a_estado) for e in eventos] == [
        ("", "publicada"),
        ("publicada", "con_ofertas"),
    ]
    assert eventos.last().actor == primero.usuario


def test_una_oferta_nueva_reemplaza_a_la_anterior(pedir, tecnico_listo):
    _, solicitud = pedir()
    tecnico, _ = tecnico_listo()
    ofertar(tecnico, solicitud, neto=12_000)
    segunda = ofertar(tecnico, solicitud, neto=9_000).json()

    assert estados_de(solicitud) == ["descartada", "vigente"]
    (mia,) = tecnico.get("/api/v1/ofertas").json()
    assert (mia["id"], mia["neto"]) == (segunda["id"], 9_000)


def test_la_oferta_usa_los_parametros_con_que_se_publico_la_solicitud(
    pedir, tecnico_listo, ops_http
):
    _, solicitud = pedir()  # publicada con la versión 1: comisión Base de 20 %
    precios.editar_parametros(cambios={"markup_base": "0.30"}, editado_por=ops_http.usuario)
    tecnico, _ = tecnico_listo()
    assert ofertar(tecnico, solicitud).json()["total_cliente"] == 12_360  # sigue con 20 %

    _, nueva = pedir(celular="+51933333333")  # esta ya nace con la versión 2
    assert ofertar(tecnico, nueva).json()["total_cliente"] == 13_540


@pytest.mark.parametrize(
    ("cambios", "codigo"),
    [
        ({"neto": 0}, "monto_de_oferta_invalido"),
        ({"neto": 500}, "monto_de_oferta_invalido"),  # menos de S/ 10
        ({"neto": 9_000_000}, "monto_de_oferta_invalido"),
        ({"llegada_min": 0}, "llegada_invalida"),
        ({"llegada_min": 20_000}, "llegada_invalida"),
        ({"mensaje": "Llámame al 987654321 y arreglamos"}, "contacto_no_permitido"),
        ({"mensaje": "Te atiendo por wasap"}, "contacto_no_permitido"),
    ],
)
def test_ofertas_que_no_cumplen_las_reglas(pedir, tecnico_listo, cambios, codigo):
    _, solicitud = pedir()
    tecnico, _ = tecnico_listo()
    respuesta = ofertar(tecnico, solicitud, **cambios)
    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == codigo
    assert not Oferta.objects.exists()
    assert Solicitud.objects.get(id=solicitud["id"]).estado == "publicada"


def test_solo_cotiza_quien_ejerce_el_oficio_y_es_del_distrito(pedir, tecnico_listo):
    _, solicitud = pedir()
    pintor, _ = tecnico_listo("+51922222223", oficios=["pintura"])
    de_miraflores, _ = tecnico_listo("+51922222224", distrito="Miraflores")

    respuesta = ofertar(pintor, solicitud)
    assert (respuesta.status_code, respuesta.json()["codigo"]) == (403, "oficio_no_habilitado")
    respuesta = ofertar(de_miraflores, solicitud)
    assert (respuesta.status_code, respuesta.json()["codigo"]) == (403, "fuera_de_tu_zona")
    assert not Oferta.objects.exists()


@pytest.mark.parametrize("estado", ["revision", "suspendido", "rechazado"])
def test_un_tecnico_que_no_esta_activo_no_oferta(pedir, tecnico_listo, estado):
    _, solicitud = pedir()
    tecnico, _ = tecnico_listo(estado=estado)
    respuesta = ofertar(tecnico, solicitud)
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "tecnico_no_activo"


def test_no_se_oferta_a_una_solicitud_que_ya_no_recibe_ofertas(asignar, pedir, tecnico_listo):
    _, _, asignada = asignar()
    cliente, cancelada = pedir(celular="+51933333333")
    cliente.post(f"/api/v1/solicitudes/{cancelada['id']}/cancelar")
    otro, _ = tecnico_listo("+51922222223")

    for solicitud in (asignada, cancelada):
        respuesta = ofertar(otro, solicitud)
        assert respuesta.status_code == 409
        assert respuesta.json()["codigo"] == "transicion_invalida"


def test_un_cliente_no_oferta_ni_un_tecnico_lee_las_ofertas_de_otros(pedir, tecnico_listo):
    cliente, solicitud = pedir()
    tecnico, _ = tecnico_listo()
    ruta = f"/api/v1/solicitudes/{solicitud['id']}/ofertas"
    assert cliente.post(ruta, OFERTA, format="json").status_code == 403
    assert tecnico.get(ruta).status_code == 403


# ------------------------------------------------------------------ lo que ve el cliente
def test_el_cliente_compara_las_ofertas_de_la_mas_barata_a_la_mas_cara(pedir, tecnico_listo):
    cliente, solicitud = pedir()
    caro, _ = tecnico_listo("+51922222222", nombre="Jorge Quispe")
    barato, _ = tecnico_listo("+51922222223", nombre="Luis Soto", nivel="elite")
    ofertar(caro, solicitud, neto=12_000)
    ofertar(barato, solicitud, neto=9_000)

    ofertas = cliente.get(f"/api/v1/solicitudes/{solicitud['id']}/ofertas").json()

    assert [o["tecnico"]["nombre"] for o in ofertas] == ["Luis Soto", "Jorge Quispe"]
    assert [o["total_cliente"] for o in ofertas] == [10_062, 14_832]
    # El cliente ve el total, no el neto del técnico, y todavía no su teléfono.
    assert set(ofertas[0]) == {
        "id",
        "estado",
        "tecnico",
        "total_cliente",
        "llegada_min",
        "mensaje",
        "creado_en",
    }
    assert set(ofertas[0]["tecnico"]) == {"id", "nombre", "nivel"}
    assert cliente.get(f"/api/v1/solicitudes/{solicitud['id']}").json()["ofertas_en_subasta"] == 2


def test_un_cliente_no_ve_las_ofertas_de_la_solicitud_de_otro(pedir, cliente_listo):
    _, solicitud = pedir()
    otro, _, _ = cliente_listo("+51933333333")
    assert otro.get(f"/api/v1/solicitudes/{solicitud['id']}/ofertas").status_code == 404


# ------------------------------------------------------------------ actualizar y confirmar
def test_al_actualizar_la_solicitud_las_ofertas_quedan_por_confirmar(pedir, tecnico_listo):
    cliente, solicitud = pedir()
    tecnico, _ = tecnico_listo()
    oferta = ofertar(tecnico, solicitud).json()

    cliente.patch(
        f"/api/v1/solicitudes/{solicitud['id']}", {"aclaracion": "Es en el piso 12"}, format="json"
    )

    assert estados_de(solicitud) == ["desactualizada"]
    assert tecnico.get(RADAR).json()[0]["aclaraciones"] == ["Es en el piso 12"]
    # Mientras no la confirme, el cliente no puede elegirla.
    respuesta = cliente.post(f"/api/v1/ofertas/{oferta['id']}/elegir")
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "oferta_desactualizada"
    assert Solicitud.objects.get(id=solicitud["id"]).estado == "con_ofertas"


def test_el_tecnico_confirma_su_oferta_y_vuelve_a_valer(pedir, tecnico_listo):
    cliente, solicitud = pedir()
    tecnico, _ = tecnico_listo()
    oferta = ofertar(tecnico, solicitud).json()
    cliente.patch(
        f"/api/v1/solicitudes/{solicitud['id']}", {"aclaracion": "Piso 12"}, format="json"
    )

    respuesta = tecnico.post(f"/api/v1/ofertas/{oferta['id']}/confirmar")

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert (cuerpo["estado"], cuerpo["version_solicitud"]) == ("confirmada", 2)
    assert cuerpo["total_cliente"] == oferta["total_cliente"]  # mantiene su precio
    assert cliente.post(f"/api/v1/ofertas/{oferta['id']}/elegir").status_code == 200


def test_tras_actualizar_tambien_puede_enviar_un_precio_nuevo(pedir, tecnico_listo):
    cliente, solicitud = pedir()
    tecnico, _ = tecnico_listo()
    ofertar(tecnico, solicitud)
    cliente.patch(
        f"/api/v1/solicitudes/{solicitud['id']}", {"aclaracion": "Piso 12"}, format="json"
    )

    nueva = ofertar(tecnico, solicitud, neto=11_000).json()

    assert estados_de(solicitud) == ["descartada", "vigente"]
    assert nueva["version_solicitud"] == 2


def test_no_hay_nada_que_confirmar_si_la_oferta_esta_al_dia(pedir, tecnico_listo):
    _, solicitud = pedir()
    tecnico, _ = tecnico_listo()
    oferta = ofertar(tecnico, solicitud).json()
    respuesta = tecnico.post(f"/api/v1/ofertas/{oferta['id']}/confirmar")
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "oferta_ya_esta_al_dia"


def test_un_tecnico_no_confirma_la_oferta_de_otro(pedir, tecnico_listo):
    cliente, solicitud = pedir()
    dueño, _ = tecnico_listo("+51922222222")
    otro, _ = tecnico_listo("+51922222223")
    oferta = ofertar(dueño, solicitud).json()
    cliente.patch(
        f"/api/v1/solicitudes/{solicitud['id']}", {"aclaracion": "Piso 12"}, format="json"
    )

    respuesta = otro.post(f"/api/v1/ofertas/{oferta['id']}/confirmar")
    assert respuesta.status_code == 404
    assert estados_de(solicitud) == ["desactualizada"]


# ------------------------------------------------------------------ elegir
def test_el_cliente_elige_y_la_solicitud_queda_asignada(pedir, tecnico_listo):
    cliente, solicitud = pedir()
    elegido_http, elegido = tecnico_listo("+51922222222", nombre="Jorge Quispe", nivel="pro")
    otro_http, _ = tecnico_listo("+51922222223")
    oferta = ofertar(elegido_http, solicitud).json()
    ofertar(otro_http, solicitud, neto=9_000)

    respuesta = cliente.post(f"/api/v1/ofertas/{oferta['id']}/elegir")

    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "elegida"
    assert estados_de(solicitud) == ["elegida", "descartada"]

    cuerpo = cliente.get(f"/api/v1/solicitudes/{solicitud['id']}").json()
    assert cuerpo["estado"] == "asignada"
    # Recién ahora el cliente ve el teléfono del técnico...
    assert cuerpo["tecnico"] == {
        "id": str(elegido.id),
        "nombre": "Jorge Quispe",
        "celular": "+51922222222",
        "nivel": "pro",
    }
    # ...su código de llegada, de 4 dígitos...
    assert len(cuerpo["codigo"]) == 4 and cuerpo["codigo"].isdigit()
    # ...y el precio, que es el mismo total que vio en la oferta.
    assert cuerpo["total"] == {
        "neto": 10_000,
        "ampliaciones_neto": 0,
        "tarifa": 1_500,
        "fiscal": 0,
        "igv": 270,
        "total": oferta["total_cliente"],
    }
    assert cuerpo["acciones"] == ["cancelar"]

    evento = SolicitudEvento.objects.filter(solicitud_id=solicitud["id"]).last()
    assert (evento.de_estado, evento.a_estado, evento.actor) == (
        "con_ofertas",
        "asignada",
        cliente.usuario,
    )
    assert evento.metadata == {"oferta": oferta["id"], "neto": 10_000}


def test_el_total_no_cambia_si_despues_le_cambian_el_nivel_al_tecnico(asignar, ops_http):
    cliente, _, solicitud = asignar(nivel="base")
    assert solicitud["total"]["total"] == 12_360
    tecnico_id = solicitud["tecnico"]["id"]

    servicios_de_tecnicos.cambiar_nivel(tecnico_id, nivel="elite", por=ops_http.usuario)

    despues = cliente.get(f"/api/v1/solicitudes/{solicitud['id']}").json()
    assert despues["total"]["total"] == 12_360  # se cotizó como Base y así se queda
    assert despues["tecnico"]["nivel"] == "elite"  # su nivel de hoy sí se muestra


def test_no_se_eligen_dos_ofertas(pedir, tecnico_listo):
    cliente, solicitud = pedir()
    primero, _ = tecnico_listo("+51922222222")
    segundo, _ = tecnico_listo("+51922222223")
    una = ofertar(primero, solicitud).json()
    otra = ofertar(segundo, solicitud).json()
    cliente.post(f"/api/v1/ofertas/{una['id']}/elegir")

    for oferta in (otra, una):
        respuesta = cliente.post(f"/api/v1/ofertas/{oferta['id']}/elegir")
        assert respuesta.status_code == 409
        assert respuesta.json()["codigo"] == "oferta_no_vigente"
    assert Solicitud.objects.get(id=solicitud["id"]).tecnico.usuario == primero.usuario


def test_un_cliente_no_elige_en_la_solicitud_de_otro(pedir, tecnico_listo, cliente_listo):
    _, solicitud = pedir()
    tecnico, _ = tecnico_listo()
    oferta = ofertar(tecnico, solicitud).json()
    otro, _, _ = cliente_listo("+51933333333")

    respuesta = otro.post(f"/api/v1/ofertas/{oferta['id']}/elegir")
    assert respuesta.status_code == 404
    assert tecnico.post(f"/api/v1/ofertas/{oferta['id']}/elegir").status_code == 403
    assert Solicitud.objects.get(id=solicitud["id"]).estado == "con_ofertas"


def test_no_se_elige_a_un_tecnico_que_ya_no_esta_activo(pedir, tecnico_listo, ops_http):
    cliente, solicitud = pedir()
    tecnico_http, tecnico = tecnico_listo()
    oferta = ofertar(tecnico_http, solicitud).json()
    servicios_de_tecnicos.suspender(tecnico.id, por=ops_http.usuario)

    respuesta = cliente.post(f"/api/v1/ofertas/{oferta['id']}/elegir")
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "tecnico_no_disponible"


def test_al_cancelar_la_solicitud_sus_ofertas_salen_de_la_subasta(pedir, tecnico_listo):
    cliente, solicitud = pedir()
    tecnico, _ = tecnico_listo()
    ofertar(tecnico, solicitud)
    cliente.post(f"/api/v1/solicitudes/{solicitud['id']}/cancelar")

    assert estados_de(solicitud) == ["descartada"]
    assert tecnico.get("/api/v1/ofertas").json() == []


def test_la_regla_del_radar_y_la_de_ofertar_son_la_misma(pedir, tecnico_listo):
    """Lo que un técnico ve en su radar es exactamente lo que puede cotizar."""
    cliente, _ = pedir()
    pedir(http=cliente, categoria="pintura", detalle="Pintar la sala")
    pedir(http=cliente, distrito="Miraflores", detalle="Fuga en el baño")
    tecnico, _ = tecnico_listo(oficios=["gasfiteria"])

    en_el_radar = {item["id"] for item in tecnico.get(RADAR).json()}
    puede_cotizar = {
        str(solicitud.id)
        for solicitud in Solicitud.objects.all()
        if ofertar(tecnico, {"id": solicitud.id}).status_code == 201
    }
    assert en_el_radar == puede_cotizar
    assert len(en_el_radar) == 1
