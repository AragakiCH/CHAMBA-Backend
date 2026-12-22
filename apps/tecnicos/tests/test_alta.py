"""Pruebas del alta de un técnico: registro, documentos, examen y datos de su cuenta."""

import pytest

from apps.comun.almacenes import almacen_privado
from apps.cuentas.models import Usuario
from apps.tecnicos.dominio import examen, ruc
from apps.tecnicos.models import Tecnico, TecnicoDocumento

from .conftest import DATOS_DE_REGISTRO, JPG, PDF, PNG, archivo

pytestmark = pytest.mark.django_db

REGISTRO = "/api/v1/tecnicos/registro"
YO = "/api/v1/tecnicos/yo"
DOCUMENTOS = "/api/v1/tecnicos/yo/documentos"
EXAMEN = "/api/v1/tecnicos/examen"
CORRECTAS = [pregunta.correcta for pregunta in examen.PREGUNTAS]


def subir(cliente, tipo: str, nombre: str = "dni.jpg", contenido: bytes = JPG):
    return cliente.post(
        DOCUMENTOS, {"tipo": tipo, "archivo": archivo(nombre, contenido)}, format="multipart"
    )


# ------------------------------------------------------------------ registro
def test_un_cliente_se_registra_como_tecnico(sesion_de):
    cliente, usuario = sesion_de()
    respuesta = cliente.post(REGISTRO, DATOS_DE_REGISTRO, format="json")

    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert cuerpo["estado"] == "revision"
    assert cuerpo["nivel"] == "base"
    assert cuerpo["en_linea"] is False
    assert cuerpo["nombre"] == "Jorge Quispe"
    assert cuerpo["distrito"] == "Lince"
    assert cuerpo["oficios"] == ["gasfiteria", "electricidad"]  # el primero es el principal
    assert cuerpo["documentos"] == []
    assert cuerpo["strikes"] == 0
    assert cuerpo["faltan"] == [
        "subir_dni",
        "subir_selfie",
        "subir_antecedentes",
        "subir_fotos_de_evidencia",
        "aprobar_examen",
        "firmar_mandato_sunat",
    ]

    usuario.refresh_from_db()
    assert usuario.rol == "tecnico"  # un celular, un rol: ya no es cliente
    assert usuario.documento == "45871234"
    assert usuario.nombre == "Jorge Quispe"


def test_tras_registrarse_la_misma_sesion_ya_entra_como_tecnico(sesion_de):
    cliente, _ = sesion_de()
    assert cliente.get(YO).status_code == 403  # todavía es cliente
    cliente.post(REGISTRO, DATOS_DE_REGISTRO, format="json")
    assert cliente.get(YO).status_code == 200  # no hace falta volver a ingresar


def test_no_se_registra_dos_veces(registrar_tecnico):
    cliente, _ = registrar_tecnico()
    respuesta = cliente.post(REGISTRO, DATOS_DE_REGISTRO, format="json")
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "ya_es_tecnico"
    assert Tecnico.objects.count() == 1


@pytest.mark.parametrize("rol", ["ops", "admin_b2b"])
def test_solo_una_cuenta_de_cliente_puede_registrarse(sesion_de, rol):
    cliente, usuario = sesion_de(rol=rol)
    respuesta = cliente.post(REGISTRO, DATOS_DE_REGISTRO, format="json")
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "rol_no_admite_registro"
    usuario.refresh_from_db()
    assert usuario.rol == rol


def test_el_registro_pide_sesion(cliente_http):
    assert cliente_http.post(REGISTRO, DATOS_DE_REGISTRO, format="json").status_code == 401


@pytest.mark.parametrize(
    ("cambios", "codigo"),
    [
        ({"acepta_terminos": False}, "terminos_no_aceptados"),
        ({"dni": "1234"}, "dni_requerido"),
        ({"dni": "20100047218"}, "dni_requerido"),  # un RUC no sirve: se pide el DNI
        ({"oficios": ["gasfiteria", "astrologia"]}, "oficios_invalidos"),
    ],
)
def test_registros_que_no_cumplen_las_reglas(sesion_de, cambios, codigo):
    cliente, usuario = sesion_de()
    respuesta = cliente.post(REGISTRO, {**DATOS_DE_REGISTRO, **cambios}, format="json")
    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == codigo
    usuario.refresh_from_db()
    assert usuario.rol == "cliente"  # nada cambió
    assert usuario.nombre == ""
    assert not Tecnico.objects.exists()


def test_el_error_dice_que_oficios_no_existen(sesion_de):
    cliente, _ = sesion_de()
    datos = {**DATOS_DE_REGISTRO, "oficios": ["gasfiteria", "astrologia"]}
    cuerpo = cliente.post(REGISTRO, datos, format="json").json()
    assert cuerpo["detalles"] == {"desconocidos": ["astrologia"]}


def test_no_mas_de_tres_oficios(sesion_de):
    cliente, _ = sesion_de()
    datos = {**DATOS_DE_REGISTRO, "oficios": ["gasfiteria", "electricidad", "pintura", "aire"]}
    assert cliente.post(REGISTRO, datos, format="json").status_code == 400


def test_los_oficios_repetidos_cuentan_una_vez(registrar_tecnico):
    _, tecnico = registrar_tecnico(oficios=["pintura", "pintura", "aire"])
    assert [o.categoria.slug for o in tecnico.oficios_elegidos.all()] == ["pintura", "aire"]


def test_el_dni_se_acepta_con_espacios(registrar_tecnico):
    _, tecnico = registrar_tecnico(dni="4587 1234")
    assert tecnico.usuario.documento == "45871234"


# ------------------------------------------------------------------ mi cuenta
def test_mi_cuenta_es_solo_para_tecnicos(sesion_de, cliente_http):
    assert cliente_http.get(YO).status_code == 401
    cliente, _ = sesion_de()
    assert cliente.get(YO).status_code == 403


def test_un_tecnico_sin_perfil_recibe_404(sesion_de):
    """Caso raro: Operaciones puso el rol a mano en el Admin y no hay fila en `tecnicos`."""
    cliente, _ = sesion_de(rol="tecnico")
    respuesta = cliente.get(YO)
    assert respuesta.status_code == 404
    assert respuesta.json()["codigo"] == "tecnico_no_encontrado"


def test_registrar_el_ruc_10(registrar_tecnico):
    cliente, tecnico = registrar_tecnico()
    numero = ruc.ruc10_de("45871234")
    respuesta = cliente.patch(YO, {"ruc10": numero, "cuenta_banco": " 19312345678012 "})
    assert respuesta.status_code == 200
    assert respuesta.json()["ruc10"] == numero
    tecnico.refresh_from_db()
    assert (tecnico.ruc10, tecnico.cuenta_banco) == (numero, "19312345678012")


def test_el_ruc_debe_ser_el_de_su_dni(registrar_tecnico):
    cliente, tecnico = registrar_tecnico()
    respuesta = cliente.patch(YO, {"ruc10": ruc.ruc10_de("41223344")})
    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == "ruc_invalido"
    tecnico.refresh_from_db()
    assert tecnico.ruc10 == ""


def test_cambiar_los_oficios_reemplaza_los_anteriores(registrar_tecnico):
    cliente, _ = registrar_tecnico()
    respuesta = cliente.patch(YO, {"oficios": ["cerrajeria"]}, format="json")
    assert respuesta.status_code == 200
    assert respuesta.json()["oficios"] == ["cerrajeria"]


def test_actualizar_solo_cambia_lo_que_llega(registrar_tecnico):
    cliente, tecnico = registrar_tecnico()
    cliente.patch(YO, {"cuenta_banco": "19312345678012"})
    cuerpo = cliente.patch(YO, {}).json()
    assert cuerpo["cuenta_banco"] == "19312345678012"
    assert cuerpo["oficios"] == ["gasfiteria", "electricidad"]


def test_un_tecnico_no_cambia_su_dni_desde_el_perfil(registrar_tecnico):
    cliente, tecnico = registrar_tecnico()
    respuesta = cliente.patch("/api/v1/yo", {"documento": "41223344"})
    assert respuesta.status_code == 409
    assert respuesta.json()["codigo"] == "documento_bloqueado"
    # Lo demás del perfil sí lo cambia, y reenviar el mismo DNI no es un cambio.
    assert cliente.patch("/api/v1/yo", {"email": "jorge@correo.pe"}).status_code == 200
    assert cliente.patch("/api/v1/yo", {"documento": "45871234"}).status_code == 200
    assert Usuario.objects.get(id=tecnico.usuario_id).documento == "45871234"


# ------------------------------------------------------------------ documentos
def test_subir_un_documento_lo_deja_pendiente(registrar_tecnico):
    cliente, tecnico = registrar_tecnico()
    respuesta = subir(cliente, "dni")

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["tipo"] == "dni"
    assert cuerpo["estado"] == "pendiente"
    assert cuerpo["vence_en"] is None
    assert "archivo" not in cuerpo  # un documento privado no tiene dirección

    documento = TecnicoDocumento.objects.get(tecnico=tecnico, tipo="dni")
    # El nombre guardado no viene del usuario: carpeta del técnico, tipo e identificador.
    assert documento.archivo.name.startswith(f"tecnicos/{tecnico.id}/dni-")
    assert documento.archivo.name.endswith(".jpg")
    assert almacen_privado().open(documento.archivo.name).read() == JPG
    assert "subir_dni" not in cliente.get(YO).json()["faltan"]


def test_el_nombre_del_archivo_no_decide_donde_se_guarda(registrar_tecnico):
    cliente, tecnico = registrar_tecnico()
    assert subir(cliente, "dni", "../../../etc/passwd.jpg").status_code == 200
    documento = TecnicoDocumento.objects.get(tecnico=tecnico, tipo="dni")
    assert documento.archivo.name.startswith(f"tecnicos/{tecnico.id}/dni-")
    assert ".." not in documento.archivo.name


def test_volver_a_subir_reemplaza_y_borra_el_anterior(
    registrar_tecnico, ops, django_capture_on_commit_callbacks
):
    cliente, tecnico = registrar_tecnico()
    subir(cliente, "antecedentes", "cul.pdf", PDF)
    primero = TecnicoDocumento.objects.get(tecnico=tecnico, tipo="antecedentes")
    nombre_anterior = primero.archivo.name
    ops.post(
        f"/api/v1/tecnicos/documentos/{primero.id}/revision",
        {"aprobado": True, "vence_en": "2027-03-01"},
    )

    with django_capture_on_commit_callbacks(execute=True):
        respuesta = subir(cliente, "antecedentes", "cul.png", PNG)

    assert respuesta.status_code == 200
    assert respuesta.json() == {
        "id": str(primero.id),  # es el mismo registro: hay uno por tipo
        "tipo": "antecedentes",
        "estado": "pendiente",  # vuelve a revisión
        "vence_en": None,
    }
    assert TecnicoDocumento.objects.filter(tecnico=tecnico).count() == 1
    assert not almacen_privado().exists(nombre_anterior)
    primero.refresh_from_db()
    assert almacen_privado().open(primero.archivo.name).read() == PNG


@pytest.mark.parametrize(
    ("tipo", "nombre", "contenido", "estado_http"),
    [
        ("selfie", "selfie.pdf", PDF, 422),  # una selfie es una imagen
        ("dni", "dni.jpg", PDF, 422),  # el contenido no es lo que dice el nombre
        ("dni", "dni.gif", b"GIF89a", 422),
        ("dni", "dni.jpg", b"", 400),  # vacío: ni siquiera pasa la validación de entrada
    ],
)
def test_archivos_que_no_se_aceptan(registrar_tecnico, tipo, nombre, contenido, estado_http):
    cliente, tecnico = registrar_tecnico()
    respuesta = subir(cliente, tipo, nombre, contenido)
    assert respuesta.status_code == estado_http
    assert not TecnicoDocumento.objects.filter(tecnico=tecnico).exists()


def test_un_archivo_falso_dice_por_que_no_pasa(registrar_tecnico):
    cliente, _ = registrar_tecnico()
    respuesta = subir(cliente, "dni", "dni.jpg", PDF)
    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == "archivo_invalido"


def test_el_examen_no_se_sube_como_archivo(registrar_tecnico):
    cliente, _ = registrar_tecnico()
    assert subir(cliente, "examen").status_code == 400


# ------------------------------------------------------------------ descarga privada
def test_el_dueño_y_operaciones_descargan_el_documento(registrar_tecnico, ops):
    cliente, tecnico = registrar_tecnico()
    subir(cliente, "antecedentes", "cul.pdf", PDF)
    documento = TecnicoDocumento.objects.get(tecnico=tecnico)
    ruta = f"/api/v1/tecnicos/documentos/{documento.id}/archivo"

    for quien in (cliente, ops):
        respuesta = quien.get(ruta)
        assert respuesta.status_code == 200
        assert respuesta["Content-Type"] == "application/pdf"
        assert b"".join(respuesta.streaming_content) == PDF


def test_nadie_mas_descarga_el_documento(registrar_tecnico, sesion_de, cliente_http):
    cliente, tecnico = registrar_tecnico()
    subir(cliente, "dni")
    documento = TecnicoDocumento.objects.get(tecnico=tecnico)
    ruta = f"/api/v1/tecnicos/documentos/{documento.id}/archivo"

    otro_tecnico, _ = registrar_tecnico("+51900000002", dni="41223344")
    un_cliente, _ = sesion_de("+51900000003")
    assert otro_tecnico.get(ruta).status_code == 404  # no se revela que existe
    assert un_cliente.get(ruta).status_code == 404
    assert cliente_http.get(ruta).status_code == 401


def test_el_examen_no_tiene_archivo_que_descargar(registrar_tecnico):
    cliente, tecnico = registrar_tecnico()
    cliente.post(EXAMEN, {"respuestas": CORRECTAS}, format="json")
    documento = TecnicoDocumento.objects.get(tecnico=tecnico, tipo="examen")
    assert cliente.get(f"/api/v1/tecnicos/documentos/{documento.id}/archivo").status_code == 404


# ------------------------------------------------------------------ examen
def test_las_preguntas_llegan_sin_la_respuesta(registrar_tecnico):
    cliente, _ = registrar_tecnico()
    preguntas = cliente.get(EXAMEN).json()
    assert len(preguntas) == 3
    for pregunta in preguntas:
        assert set(pregunta) == {"texto", "opciones"}
        assert len(pregunta["opciones"]) == 3


def test_aprobar_el_examen_queda_registrado(registrar_tecnico):
    cliente, tecnico = registrar_tecnico()
    respuesta = cliente.post(EXAMEN, {"respuestas": CORRECTAS}, format="json")
    assert respuesta.status_code == 200
    assert respuesta.json()["tipo"] == "examen"
    assert respuesta.json()["estado"] == "aprobado"
    assert "aprobar_examen" not in cliente.get(YO).json()["faltan"]


def test_desaprobar_no_registra_nada_y_se_puede_reintentar(registrar_tecnico):
    cliente, tecnico = registrar_tecnico()
    malas = [(c + 1) % 3 for c in CORRECTAS]
    respuesta = cliente.post(EXAMEN, {"respuestas": malas}, format="json")
    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == "examen_no_aprobado"
    assert not TecnicoDocumento.objects.filter(tecnico=tecnico).exists()

    assert cliente.post(EXAMEN, {"respuestas": CORRECTAS}, format="json").status_code == 200


def test_el_examen_es_solo_para_tecnicos(sesion_de):
    cliente, _ = sesion_de()
    assert cliente.get(EXAMEN).status_code == 403
