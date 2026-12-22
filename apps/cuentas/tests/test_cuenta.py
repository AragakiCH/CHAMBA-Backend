"""Pruebas del perfil, las direcciones, los dispositivos y los consentimientos."""

import pytest
from django.db import IntegrityError, transaction

from apps.cuentas.models import Consentimiento, Direccion, Dispositivo, Usuario

pytestmark = pytest.mark.django_db

OTRO_CELULAR = "+51999111222"
# Parque Kennedy, Miraflores.
KENNEDY = {"direccion": "Av. Pardo 1234, Miraflores", "latitud": -12.1211, "longitud": -77.0297}


# ------------------------------------------------------------------ perfil
def test_yo_devuelve_el_usuario_de_la_sesion(sesion_de):
    cliente, usuario = sesion_de(nombre="Ana Mendoza", documento="41223344")
    cuerpo = cliente.get("/api/v1/yo").json()
    assert cuerpo == {
        "id": str(usuario.id),
        "celular": "+51987654321",
        "rol": "cliente",
        "nombre": "Ana Mendoza",
        "documento": "41223344",
        "email": "",
        "distrito": "",
        "verificado_en": None,
        "perfil_completo": True,
    }


def test_completar_el_perfil(sesion_de):
    cliente, usuario = sesion_de()
    respuesta = cliente.patch(
        "/api/v1/yo",
        {"nombre": " Christian Rojas ", "documento": "4587 1234", "email": "Chris@Correo.pe"},
    )
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["nombre"] == "Christian Rojas"
    assert cuerpo["documento"] == "45871234"
    assert cuerpo["email"] == "chris@correo.pe"
    assert cuerpo["perfil_completo"] is True
    usuario.refresh_from_db()
    assert usuario.documento == "45871234"


def test_actualizar_solo_cambia_lo_que_llega(sesion_de):
    cliente, usuario = sesion_de(nombre="Ana Mendoza", documento="41223344")
    cliente.patch("/api/v1/yo", {"distrito": "Jesús María"})
    usuario.refresh_from_db()
    assert (usuario.nombre, usuario.documento, usuario.distrito) == (
        "Ana Mendoza",
        "41223344",
        "Jesús María",
    )


def test_el_documento_debe_ser_dni_o_ruc(sesion_de):
    cliente, _ = sesion_de()
    respuesta = cliente.patch("/api/v1/yo", {"documento": "12345"})
    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == "documento_invalido"


def test_el_celular_y_el_rol_no_se_cambian_desde_el_perfil(sesion_de):
    cliente, usuario = sesion_de()
    cliente.patch("/api/v1/yo", {"celular": OTRO_CELULAR, "rol": "ops", "nombre": "Ana"})
    usuario.refresh_from_db()
    assert (usuario.celular, usuario.rol, usuario.nombre) == ("+51987654321", "cliente", "Ana")


# ------------------------------------------------------------------ direcciones
def test_guardar_y_listar_direcciones(sesion_de):
    cliente, usuario = sesion_de()
    creada = cliente.post("/api/v1/direcciones", KENNEDY, format="json")
    assert creada.status_code == 201
    assert creada.json()["latitud"] == pytest.approx(-12.1211)
    assert creada.json()["longitud"] == pytest.approx(-77.0297)

    direccion = Direccion.objects.get()
    assert direccion.usuario == usuario
    # En PostGIS el punto es (longitud, latitud).
    assert (direccion.ubicacion.x, direccion.ubicacion.y) == pytest.approx((-77.0297, -12.1211))

    lista = cliente.get("/api/v1/direcciones").json()
    assert [d["direccion"] for d in lista] == ["Av. Pardo 1234, Miraflores"]


def test_corregir_y_borrar_una_direccion(sesion_de):
    cliente, _ = sesion_de()
    id_direccion = cliente.post("/api/v1/direcciones", KENNEDY, format="json").json()["id"]

    corregida = cliente.patch(
        f"/api/v1/direcciones/{id_direccion}", {"direccion": "Av. Pardo 1234, Dpto 502"}
    )
    assert corregida.status_code == 200
    assert corregida.json()["direccion"] == "Av. Pardo 1234, Dpto 502"
    assert corregida.json()["latitud"] == pytest.approx(-12.1211)  # la ubicación no cambió

    assert cliente.delete(f"/api/v1/direcciones/{id_direccion}").status_code == 204
    assert not Direccion.objects.exists()


def test_mover_el_punto_exige_latitud_y_longitud(sesion_de):
    cliente, _ = sesion_de()
    id_direccion = cliente.post("/api/v1/direcciones", KENNEDY, format="json").json()["id"]

    a_medias = cliente.patch(f"/api/v1/direcciones/{id_direccion}", {"latitud": -12.05})
    assert a_medias.status_code == 400

    completa = cliente.patch(
        f"/api/v1/direcciones/{id_direccion}",
        {"latitud": -12.0464, "longitud": -77.0428},
        format="json",
    )
    assert completa.status_code == 200
    assert completa.json()["latitud"] == pytest.approx(-12.0464)


@pytest.mark.parametrize(
    "datos",
    [
        {"direccion": "Sin punto"},
        {**KENNEDY, "latitud": -91},
        {**KENNEDY, "longitud": 181},
        {"latitud": -12.1, "longitud": -77.0},
    ],
)
def test_direccion_con_datos_invalidos(sesion_de, datos):
    cliente, _ = sesion_de()
    respuesta = cliente.post("/api/v1/direcciones", datos, format="json")
    assert respuesta.status_code == 400
    assert respuesta.json()["codigo"] == "validacion"


def test_nadie_ve_ni_toca_direcciones_ajenas(sesion_de):
    ana, _ = sesion_de()
    luis, _ = sesion_de(OTRO_CELULAR)
    id_de_ana = ana.post("/api/v1/direcciones", KENNEDY, format="json").json()["id"]

    assert luis.get("/api/v1/direcciones").json() == []
    assert luis.get(f"/api/v1/direcciones/{id_de_ana}").status_code == 404
    assert luis.patch(f"/api/v1/direcciones/{id_de_ana}", {"direccion": "x"}).status_code == 404
    assert luis.delete(f"/api/v1/direcciones/{id_de_ana}").status_code == 404
    assert Direccion.objects.count() == 1


def test_las_direcciones_exigen_sesion(cliente_http):
    assert cliente_http.get("/api/v1/direcciones").status_code == 401


# ------------------------------------------------------------------ dispositivos
def test_registrar_el_dispositivo_dos_veces_no_lo_duplica(sesion_de):
    cliente, usuario = sesion_de()
    primera = cliente.post("/api/v1/dispositivos", {"token_push": "token-fcm-1"})
    segunda = cliente.post("/api/v1/dispositivos", {"token_push": "token-fcm-1"})
    assert primera.status_code == segunda.status_code == 200
    assert primera.json()["id"] == segunda.json()["id"]
    assert Dispositivo.objects.get().usuario == usuario


def test_si_otra_cuenta_entra_en_el_mismo_telefono_el_dispositivo_pasa_a_ella(sesion_de):
    ana, _ = sesion_de()
    luis, usuario_luis = sesion_de(OTRO_CELULAR)
    ana.post("/api/v1/dispositivos", {"token_push": "token-fcm-1"})
    luis.post("/api/v1/dispositivos", {"token_push": "token-fcm-1"})
    assert Dispositivo.objects.get().usuario == usuario_luis


def test_quitar_el_dispositivo_al_cerrar_sesion(sesion_de):
    ana, _ = sesion_de()
    luis, _ = sesion_de(OTRO_CELULAR)
    id_dispositivo = ana.post("/api/v1/dispositivos", {"token_push": "token-fcm-1"}).json()["id"]

    ajeno = luis.delete(f"/api/v1/dispositivos/{id_dispositivo}")
    assert ajeno.status_code == 404
    assert ajeno.json()["codigo"] == "dispositivo_no_encontrado"

    assert ana.delete(f"/api/v1/dispositivos/{id_dispositivo}").status_code == 204
    assert not Dispositivo.objects.exists()


# ------------------------------------------------------------------ consentimientos
def test_otorgar_un_consentimiento_es_idempotente(sesion_de):
    cliente, _ = sesion_de()
    primero = cliente.post("/api/v1/consentimientos", {"tipo": "datos_personales"})
    segundo = cliente.post("/api/v1/consentimientos", {"tipo": "datos_personales"})
    assert primero.status_code == segundo.status_code == 200
    assert primero.json()["id"] == segundo.json()["id"]
    assert Consentimiento.objects.count() == 1

    vigentes = cliente.get("/api/v1/consentimientos").json()
    assert [c["tipo"] for c in vigentes] == ["datos_personales"]


def test_revocar_conserva_la_constancia(sesion_de):
    cliente, _ = sesion_de()
    cliente.post("/api/v1/consentimientos", {"tipo": "uso_fotos"})

    assert cliente.delete("/api/v1/consentimientos/uso_fotos").status_code == 204
    assert cliente.get("/api/v1/consentimientos").json() == []
    guardado = Consentimiento.objects.get()
    assert guardado.revocado_en is not None

    # Revocar dos veces: ya no hay nada vigente.
    repetido = cliente.delete("/api/v1/consentimientos/uso_fotos")
    assert repetido.status_code == 404
    assert repetido.json()["codigo"] == "consentimiento_no_vigente"


def test_volver_a_otorgar_crea_una_fila_nueva(sesion_de):
    cliente, _ = sesion_de()
    cliente.post("/api/v1/consentimientos", {"tipo": "uso_fotos"})
    cliente.delete("/api/v1/consentimientos/uso_fotos")
    cliente.post("/api/v1/consentimientos", {"tipo": "uso_fotos"})

    assert Consentimiento.objects.count() == 2
    assert Consentimiento.objects.filter(revocado_en__isnull=True).count() == 1


def test_tipo_de_consentimiento_desconocido(sesion_de):
    cliente, _ = sesion_de()
    assert cliente.post("/api/v1/consentimientos", {"tipo": "publicidad"}).status_code == 400
    assert cliente.delete("/api/v1/consentimientos/publicidad").status_code == 400


def test_la_base_impide_dos_consentimientos_vigentes_del_mismo_tipo():
    usuario = Usuario.objects.create_user("+51987654321")
    Consentimiento.objects.create(usuario=usuario, tipo="mandato_sunat")
    with pytest.raises(IntegrityError), transaction.atomic():
        Consentimiento.objects.create(usuario=usuario, tipo="mandato_sunat")


def test_los_consentimientos_son_de_cada_usuario(sesion_de):
    ana, _ = sesion_de()
    luis, _ = sesion_de(OTRO_CELULAR)
    ana.post("/api/v1/consentimientos", {"tipo": "datos_personales"})
    assert luis.get("/api/v1/consentimientos").json() == []
    assert luis.delete("/api/v1/consentimientos/datos_personales").status_code == 404
