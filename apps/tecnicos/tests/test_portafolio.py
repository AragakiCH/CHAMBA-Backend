"""Pruebas del portafolio de fotos y del perfil público del técnico."""

import pytest

from apps.comun.almacenes import almacen_publico
from apps.tecnicos.models import PortafolioFoto

from .conftest import JPG, PDF, PNG, archivo

pytestmark = pytest.mark.django_db

PORTAFOLIO = "/api/v1/tecnicos/yo/portafolio"


def agregar(cliente, nombre: str = "trabajo.jpg", contenido: bytes = JPG):
    return cliente.post(PORTAFOLIO, {"archivo": archivo(nombre, contenido)}, format="multipart")


def test_agregar_una_foto(registrar_tecnico):
    cliente, tecnico = registrar_tecnico()
    respuesta = agregar(cliente)

    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert cuerpo["visible"] is True
    assert cuerpo["verificado"] is False  # eso solo lo da un servicio confirmado
    assert cuerpo["url"].startswith(f"http://testserver/media/tecnicos/{tecnico.id}/portafolio/")
    assert cuerpo["url"].endswith(".jpg")

    foto = PortafolioFoto.objects.get(tecnico=tecnico)
    assert almacen_publico().open(foto.archivo.name).read() == JPG


def test_las_fotos_son_imagenes(registrar_tecnico):
    cliente, tecnico = registrar_tecnico()
    assert agregar(cliente, "trabajo.png", PNG).status_code == 201
    respuesta = agregar(cliente, "trabajo.pdf", PDF)
    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == "archivo_invalido"
    assert PortafolioFoto.objects.filter(tecnico=tecnico).count() == 1


def test_listar_mis_fotos_de_la_mas_nueva_a_la_mas_antigua(registrar_tecnico):
    cliente, _ = registrar_tecnico()
    primera = agregar(cliente).json()["id"]
    segunda = agregar(cliente).json()["id"]
    assert [foto["id"] for foto in cliente.get(PORTAFOLIO).json()] == [segunda, primera]


def test_con_tres_fotos_se_cumple_el_requisito(registrar_tecnico):
    cliente, _ = registrar_tecnico()
    for _ in range(2):
        agregar(cliente)
    assert "subir_fotos_de_evidencia" in cliente.get("/api/v1/tecnicos/yo").json()["faltan"]
    agregar(cliente)
    assert "subir_fotos_de_evidencia" not in cliente.get("/api/v1/tecnicos/yo").json()["faltan"]


def test_ocultar_y_volver_a_mostrar_una_foto(registrar_tecnico):
    cliente, _ = registrar_tecnico()
    foto_id = agregar(cliente).json()["id"]
    respuesta = cliente.patch(f"{PORTAFOLIO}/{foto_id}", {"visible": False})
    assert respuesta.status_code == 200
    assert respuesta.json()["visible"] is False
    assert cliente.patch(f"{PORTAFOLIO}/{foto_id}", {"visible": True}).json()["visible"] is True


def test_quitar_una_foto_borra_tambien_el_archivo(
    registrar_tecnico, django_capture_on_commit_callbacks
):
    cliente, tecnico = registrar_tecnico()
    foto_id = agregar(cliente).json()["id"]
    nombre = PortafolioFoto.objects.get(id=foto_id).archivo.name

    with django_capture_on_commit_callbacks(execute=True):
        respuesta = cliente.delete(f"{PORTAFOLIO}/{foto_id}")

    assert respuesta.status_code == 204
    assert not PortafolioFoto.objects.filter(tecnico=tecnico).exists()
    assert not almacen_publico().exists(nombre)


def test_un_tecnico_no_toca_las_fotos_de_otro(registrar_tecnico):
    dueño, _ = registrar_tecnico()
    foto_id = agregar(dueño).json()["id"]
    otro, _ = registrar_tecnico("+51900000002", dni="41223344")

    for respuesta in (
        otro.patch(f"{PORTAFOLIO}/{foto_id}", {"visible": False}),
        otro.delete(f"{PORTAFOLIO}/{foto_id}"),
    ):
        assert respuesta.status_code == 404
        assert respuesta.json()["codigo"] == "foto_no_encontrada"
    assert PortafolioFoto.objects.get(id=foto_id).visible is True


def test_el_portafolio_es_solo_para_tecnicos(sesion_de):
    cliente, _ = sesion_de()
    assert cliente.get(PORTAFOLIO).status_code == 403
    assert agregar(cliente).status_code == 403


# ------------------------------------------------------------------ perfil público
def test_un_cliente_ve_el_perfil_de_un_tecnico_activo(tecnico_activo, sesion_de):
    cliente_tecnico, tecnico = tecnico_activo()
    fotos = cliente_tecnico.get(PORTAFOLIO).json()
    cliente_tecnico.patch(f"{PORTAFOLIO}/{fotos[0]['id']}", {"visible": False})
    cliente_tecnico.patch("/api/v1/tecnicos/yo", {"cuenta_banco": "19312345678012"})

    un_cliente, _ = sesion_de("+51900000003")
    respuesta = un_cliente.get(f"/api/v1/tecnicos/{tecnico.id}/perfil")

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    # Solo lo público: ni documentos, ni RUC, ni cuenta bancaria, ni celular.
    assert set(cuerpo) == {"id", "nombre", "distrito", "nivel", "oficios", "fotos"}
    assert cuerpo["nombre"] == "Jorge Quispe"
    assert cuerpo["nivel"] == "base"
    assert cuerpo["oficios"] == ["gasfiteria", "electricidad"]
    assert [foto["id"] for foto in cuerpo["fotos"]] == [foto["id"] for foto in fotos[1:]]
    assert all(foto["url"].startswith("http://testserver/media/") for foto in cuerpo["fotos"])


def test_un_tecnico_que_no_esta_activo_no_tiene_perfil_publico(registrar_tecnico, sesion_de):
    _, tecnico = registrar_tecnico()  # sigue en revisión
    un_cliente, _ = sesion_de("+51900000003")
    respuesta = un_cliente.get(f"/api/v1/tecnicos/{tecnico.id}/perfil")
    assert respuesta.status_code == 404
    assert respuesta.json()["codigo"] == "tecnico_no_encontrado"


def test_el_perfil_publico_pide_sesion(tecnico_activo, cliente_http):
    _, tecnico = tecnico_activo()
    assert cliente_http.get(f"/api/v1/tecnicos/{tecnico.id}/perfil").status_code == 401
