"""Pruebas de lo que hace Operaciones con un técnico, y de la conexión del técnico."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.tecnicos.models import Strike, Tecnico, TecnicoDocumento

pytestmark = pytest.mark.django_db

TECNICOS = "/api/v1/tecnicos"
CONEXION = "/api/v1/tecnicos/yo/conexion"


def accion(ops, tecnico, nombre: str, datos: dict | None = None):
    return ops.post(f"{TECNICOS}/{tecnico.id}/{nombre}", datos or {}, format="json")


def revisar(ops, tecnico, *, aprobado: bool = True, **datos):
    """Operaciones revisa los tres documentos que el técnico subió."""
    for documento in TecnicoDocumento.objects.filter(tecnico=tecnico).exclude(tipo="examen"):
        respuesta = ops.post(
            f"{TECNICOS}/documentos/{documento.id}/revision",
            {"aprobado": aprobado, **datos},
            format="json",
        )
        assert respuesta.status_code == 200, respuesta.json()


# ------------------------------------------------------------------ aprobar
def test_no_se_aprueba_a_quien_le_faltan_requisitos(registrar_tecnico, ops):
    _, tecnico = registrar_tecnico()
    respuesta = accion(ops, tecnico, "aprobar")

    assert respuesta.status_code == 409
    cuerpo = respuesta.json()
    assert cuerpo["codigo"] == "requisitos_incompletos"
    assert cuerpo["detalles"]["faltan"] == [
        "subir_dni",
        "subir_selfie",
        "subir_antecedentes",
        "subir_fotos_de_evidencia",
        "aprobar_examen",
        "firmar_mandato_sunat",
    ]
    tecnico.refresh_from_db()
    assert tecnico.estado == "revision"


def test_no_se_aprueba_con_documentos_sin_revisar(registrar_tecnico, completar_requisitos, ops):
    cliente, tecnico = registrar_tecnico()
    completar_requisitos(tecnico)
    assert cliente.get("/api/v1/tecnicos/yo").json()["faltan"] == []  # él ya cumplió

    respuesta = accion(ops, tecnico, "aprobar")
    assert respuesta.status_code == 409
    assert respuesta.json()["detalles"]["faltan"] == [
        "revisar_dni",
        "revisar_selfie",
        "revisar_antecedentes",
    ]


def test_aprobar_activa_al_tecnico_en_nivel_base(registrar_tecnico, completar_requisitos, ops):
    _, tecnico = registrar_tecnico()
    completar_requisitos(tecnico)
    revisar(ops, tecnico)

    respuesta = accion(ops, tecnico, "aprobar")

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert (cuerpo["estado"], cuerpo["nivel"], cuerpo["en_linea"]) == ("activo", "base", True)
    assert cuerpo["faltan"] == []
    assert cuerpo["documento"] == "45871234"  # Operaciones sí ve el DNI
    assert cuerpo["fotos"] == 3


def test_un_documento_rechazado_impide_aprobar_hasta_que_se_suba_otro(
    registrar_tecnico, completar_requisitos, ops
):
    cliente, tecnico = registrar_tecnico()
    completar_requisitos(tecnico)
    revisar(ops, tecnico)
    selfie = TecnicoDocumento.objects.get(tecnico=tecnico, tipo="selfie")
    ops.post(f"{TECNICOS}/documentos/{selfie.id}/revision", {"aprobado": False})

    assert cliente.get("/api/v1/tecnicos/yo").json()["faltan"] == ["subir_selfie"]
    assert accion(ops, tecnico, "aprobar").json()["detalles"]["faltan"] == ["subir_selfie"]


def test_al_aprobar_un_documento_se_anota_cuando_vence(
    registrar_tecnico, completar_requisitos, ops
):
    _, tecnico = registrar_tecnico()
    completar_requisitos(tecnico)
    cul = TecnicoDocumento.objects.get(tecnico=tecnico, tipo="antecedentes")
    ruta = f"{TECNICOS}/documentos/{cul.id}/revision"

    respuesta = ops.post(ruta, {"aprobado": True, "vence_en": "2027-03-01"})
    assert respuesta.json() == {
        "id": str(cul.id),
        "tipo": "antecedentes",
        "estado": "aprobado",
        "vence_en": "2027-03-01",
    }
    # Si luego se rechaza, la fecha deja de tener sentido.
    assert ops.post(ruta, {"aprobado": False}).json()["vence_en"] is None


def test_el_examen_no_lo_revisa_operaciones(registrar_tecnico, completar_requisitos, ops):
    _, tecnico = registrar_tecnico()
    completar_requisitos(tecnico)
    examen = TecnicoDocumento.objects.get(tecnico=tecnico, tipo="examen")
    respuesta = ops.post(f"{TECNICOS}/documentos/{examen.id}/revision", {"aprobado": False})
    assert respuesta.status_code == 404
    examen.refresh_from_db()
    assert examen.estado == "aprobado"


# ------------------------------------------------------------------ rechazar, suspender, reactivar
def test_rechazar_a_un_tecnico_en_revision(registrar_tecnico, ops):
    _, tecnico = registrar_tecnico()
    respuesta = accion(ops, tecnico, "rechazar")
    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "rechazado"
    # Un rechazo es definitivo: ya no se puede aprobar.
    assert accion(ops, tecnico, "aprobar").status_code == 409


def test_suspender_desconecta_y_reactivar_vuelve_a_conectar(tecnico_activo, ops):
    _, tecnico = tecnico_activo()

    cuerpo = accion(ops, tecnico, "suspender").json()
    assert (cuerpo["estado"], cuerpo["en_linea"]) == ("suspendido", False)

    cuerpo = accion(ops, tecnico, "reactivar").json()
    assert (cuerpo["estado"], cuerpo["en_linea"]) == ("activo", True)


@pytest.mark.parametrize("nombre", ["suspender", "reactivar"])
def test_acciones_que_no_aplican_a_un_tecnico_en_revision(registrar_tecnico, ops, nombre):
    _, tecnico = registrar_tecnico()
    respuesta = accion(ops, tecnico, nombre)
    assert respuesta.status_code == 409
    cuerpo = respuesta.json()
    assert cuerpo["codigo"] == "estado_no_permite"
    assert cuerpo["detalles"] == {"estado": "revision", "accion": nombre}


def test_un_tecnico_que_no_existe(ops):
    respuesta = ops.post(f"{TECNICOS}/0b0e7a52-5b0e-4a1f-9d57-0d6a3f0c9f11/aprobar")
    assert respuesta.status_code == 404
    assert respuesta.json()["codigo"] == "tecnico_no_encontrado"


# ------------------------------------------------------------------ nivel
def test_cambiar_el_nivel(tecnico_activo, ops):
    _, tecnico = tecnico_activo()
    respuesta = accion(ops, tecnico, "nivel", {"nivel": "pro"})
    assert respuesta.status_code == 200
    assert respuesta.json()["nivel"] == "pro"
    assert accion(ops, tecnico, "nivel", {"nivel": "diamante"}).status_code == 400


# ------------------------------------------------------------------ strikes
def test_el_tercer_strike_suspende_la_cuenta(tecnico_activo, ops):
    cliente, tecnico = tecnico_activo()

    for esperado in (1, 2):
        cuerpo = accion(ops, tecnico, "strikes", {"motivo": "Cobró en efectivo"}).json()
        assert (cuerpo["strikes"], cuerpo["estado"]) == (esperado, "activo")

    cuerpo = accion(ops, tecnico, "strikes", {"motivo": "Dio su número al cliente"}).json()
    assert (cuerpo["strikes"], cuerpo["estado"], cuerpo["en_linea"]) == (3, "suspendido", False)

    strike = Strike.objects.filter(tecnico=tecnico).first()
    assert strike.motivo == "Dio su número al cliente"
    assert strike.aplicado_por == ops.usuario
    assert cliente.get("/api/v1/tecnicos/yo").json()["strikes"] == 3


def test_un_strike_necesita_motivo(tecnico_activo, ops):
    _, tecnico = tecnico_activo()
    assert accion(ops, tecnico, "strikes", {"motivo": "  "}).status_code == 400
    assert not Strike.objects.exists()


def test_los_strikes_no_cambian_el_estado_de_quien_no_esta_activo(registrar_tecnico, ops):
    _, tecnico = registrar_tecnico()
    for _ in range(3):
        cuerpo = accion(ops, tecnico, "strikes", {"motivo": "Fuga"}).json()
    assert (cuerpo["strikes"], cuerpo["estado"]) == (3, "revision")


# ------------------------------------------------------------------ listar
def test_listar_y_filtrar_por_estado(registrar_tecnico, tecnico_activo, ops):
    _, en_revision = registrar_tecnico("+51900000002", dni="41223344", nombre="Luis Soto")
    _, activo = tecnico_activo("+51900000003")

    todos = ops.get(TECNICOS).json()
    assert {t["id"] for t in todos} == {str(en_revision.id), str(activo.id)}

    por_aprobar = ops.get(TECNICOS, {"estado": "revision"}).json()
    assert [t["nombre"] for t in por_aprobar] == ["Luis Soto"]
    assert por_aprobar[0]["faltan"][0] == "subir_dni"  # qué le falta, visto por Operaciones


def test_ver_un_tecnico(registrar_tecnico, ops):
    _, tecnico = registrar_tecnico()
    cuerpo = ops.get(f"{TECNICOS}/{tecnico.id}").json()
    assert cuerpo["id"] == str(tecnico.id)
    assert cuerpo["usuario_id"] == str(tecnico.usuario_id)
    assert cuerpo["celular"] == "+51987654321"


def test_la_lista_hace_las_mismas_consultas_con_pocos_o_muchos_tecnicos(registrar_tecnico, ops):
    def consultas_al_listar(esperados: int) -> int:
        with CaptureQueriesContext(connection) as consultas:
            assert len(ops.get(TECNICOS).json()) == esperados
        return len(consultas)

    registrar_tecnico("+51900000100", dni="41223340")
    con_uno = consultas_al_listar(1)
    for n in range(1, 5):
        registrar_tecnico(f"+5190000010{n}", dni=f"4122334{n}")
    assert consultas_al_listar(5) == con_uno


# ------------------------------------------------------------------ permisos
@pytest.mark.parametrize(
    ("metodo", "ruta"),
    [
        ("get", ""),
        ("get", "/{id}"),
        ("post", "/{id}/aprobar"),
        ("post", "/{id}/rechazar"),
        ("post", "/{id}/suspender"),
        ("post", "/{id}/reactivar"),
        ("post", "/{id}/nivel"),
        ("post", "/{id}/strikes"),
    ],
)
def test_solo_operaciones_administra_tecnicos(registrar_tecnico, sesion_de, metodo, ruta):
    tecnico_http, tecnico = registrar_tecnico()
    cliente_http, _ = sesion_de("+51900000003")
    url = TECNICOS + ruta.format(id=tecnico.id)
    for quien in (tecnico_http, cliente_http):
        assert getattr(quien, metodo)(url).status_code == 403
    tecnico.refresh_from_db()
    assert tecnico.estado == "revision"


def test_un_tecnico_no_revisa_sus_propios_documentos(registrar_tecnico, completar_requisitos):
    cliente, tecnico = registrar_tecnico()
    completar_requisitos(tecnico)
    dni = TecnicoDocumento.objects.get(tecnico=tecnico, tipo="dni")
    respuesta = cliente.post(f"{TECNICOS}/documentos/{dni.id}/revision", {"aprobado": True})
    assert respuesta.status_code == 403


# ------------------------------------------------------------------ conexión
def test_un_tecnico_en_revision_no_puede_conectarse(registrar_tecnico):
    cliente, tecnico = registrar_tecnico()
    respuesta = cliente.post(CONEXION, {"en_linea": True})
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "tecnico_no_activo"
    assert respuesta.json()["detalles"] == {"estado": "revision"}


def test_un_tecnico_activo_se_desconecta_y_se_conecta(tecnico_activo):
    cliente, tecnico = tecnico_activo()
    assert cliente.post(CONEXION, {"en_linea": False}).json()["en_linea"] is False
    assert cliente.post(CONEXION, {"en_linea": True}).json()["en_linea"] is True


def test_un_tecnico_suspendido_no_se_conecta_pero_si_se_desconecta(tecnico_activo, ops):
    cliente, tecnico = tecnico_activo()
    accion(ops, tecnico, "suspender")
    assert cliente.post(CONEXION, {"en_linea": True}).status_code == 409
    assert cliente.post(CONEXION, {"en_linea": False}).status_code == 200


# ------------------------------------------------------------------ auditoría
def test_las_acciones_de_operaciones_dejan_rastro(tecnico_activo, ops, rastro):
    _, tecnico = tecnico_activo()
    rastro.clear()
    accion(ops, tecnico, "suspender")
    (linea,) = rastro
    assert linea.startswith(f"tecnico.suspender por={ops.usuario.id} objeto=Tecnico:{tecnico.id}")
    assert "de=activo a=suspendido" in linea


# ------------------------------------------------------------------ Django Admin
@pytest.fixture
def admin_http(client):
    """Navegador con sesión en Django Admin."""
    from apps.cuentas.models import Usuario

    usuario = Usuario.objects.create_superuser("+51900000008", "clave-de-pruebas-123")
    client.force_login(usuario)
    client.usuario = usuario
    return client


def test_las_pantallas_del_admin_abren(admin_http, tecnico_activo):
    _, tecnico = tecnico_activo()
    documento = TecnicoDocumento.objects.filter(tecnico=tecnico, tipo="dni").get()
    for ruta in (
        "/admin/tecnicos/tecnico/",
        f"/admin/tecnicos/tecnico/{tecnico.id}/change/",
        "/admin/tecnicos/tecnicodocumento/",
        f"/admin/tecnicos/tecnicodocumento/{documento.id}/change/",
        "/admin/tecnicos/portafoliofoto/",
        "/admin/tecnicos/strike/",
        "/admin/precios/parametro/",
        "/admin/solicitudes/categoria/",
    ):
        assert admin_http.get(ruta).status_code == 200, ruta


def test_el_admin_enlaza_la_descarga_privada_y_la_sesion_del_admin_la_abre(
    admin_http, tecnico_activo
):
    _, tecnico = tecnico_activo()
    documento = TecnicoDocumento.objects.filter(tecnico=tecnico, tipo="dni").get()
    ruta = f"/api/v1/tecnicos/documentos/{documento.id}/archivo"

    pagina = admin_http.get("/admin/tecnicos/tecnicodocumento/").content.decode()
    assert ruta in pagina
    assert admin_http.get(ruta).status_code == 200


def test_el_admin_muestra_al_tecnico_por_su_nombre_y_no_lista_el_examen(admin_http, tecnico_activo):
    tecnico_activo()
    pagina = admin_http.get("/admin/tecnicos/tecnicodocumento/").content.decode()
    assert "Jorge Quispe" in pagina
    assert "3 documentos de técnicos" in pagina  # dni, selfie y antecedentes; el examen no


def test_aprobar_desde_el_admin_usa_las_mismas_reglas(admin_http, registrar_tecnico):
    _, tecnico = registrar_tecnico()
    respuesta = admin_http.post(
        "/admin/tecnicos/tecnico/",
        {"action": "aprobar", "_selected_action": [str(tecnico.id)]},
        follow=True,
    )
    assert respuesta.status_code == 200
    mensajes = [str(m) for m in respuesta.context["messages"]]
    assert any("falta completar o revisar" in m for m in mensajes)
    assert Tecnico.objects.get(id=tecnico.id).estado == "revision"


def test_aprobar_y_cambiar_nivel_desde_el_admin(
    admin_http, registrar_tecnico, completar_requisitos
):
    _, tecnico = registrar_tecnico()
    completar_requisitos(tecnico)
    documentos = TecnicoDocumento.objects.filter(tecnico=tecnico).exclude(tipo="examen")

    admin_http.post(
        "/admin/tecnicos/tecnicodocumento/",
        {"action": "aprobar", "_selected_action": [str(d.id) for d in documentos]},
    )
    assert {d.estado for d in documentos.all()} == {"aprobado"}

    for nombre in ("aprobar", "pasar_a_elite"):
        admin_http.post(
            "/admin/tecnicos/tecnico/", {"action": nombre, "_selected_action": [str(tecnico.id)]}
        )
    tecnico.refresh_from_db()
    assert (tecnico.estado, tecnico.nivel) == ("activo", "elite")
