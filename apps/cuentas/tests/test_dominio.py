"""Pruebas del dominio de cuentas. No tocan la base de datos."""

from datetime import UTC, datetime, timedelta

import pytest

from apps.cuentas.dominio import celular, otp, perfil
from apps.cuentas.dominio.errores import CelularInvalido, DocumentoInvalido

SECRETO = b"secreto-de-prueba"
AHORA = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)


# ------------------------------------------------------------------ celular
@pytest.mark.parametrize(
    "escrito",
    [
        "987654321",
        "987 654 321",
        "+51987654321",
        "51987654321",
        "+51 987-654-321",
        "0051987654321",
        " (+51) 987 654 321 ",
    ],
)
def test_el_celular_siempre_queda_en_el_mismo_formato(escrito):
    assert celular.normalizar(escrito) == "+51987654321"


@pytest.mark.parametrize(
    "escrito",
    ["", "12345", "887654321", "9876543210", "98765432a", "+1 415 555 0100", "014445566", None],
)
def test_solo_se_aceptan_celulares_del_peru(escrito):
    with pytest.raises(CelularInvalido):
        celular.normalizar(escrito)
    assert not celular.es_valido(escrito)


def test_meta_recibe_el_numero_sin_el_signo_mas():
    assert celular.para_whatsapp("987 654 321") == "51987654321"


# ------------------------------------------------------------------ código
def test_el_codigo_tiene_seis_digitos():
    for _ in range(200):
        codigo = otp.generar()
        assert len(codigo) == 6
        assert codigo.isdigit()


def test_la_huella_depende_del_celular_del_codigo_y_del_secreto():
    huella = otp.huella("+51987654321", "482913", SECRETO)
    assert len(huella) == 64
    assert huella == otp.huella("+51987654321", "482913", SECRETO)
    assert huella != otp.huella("+51987654322", "482913", SECRETO)
    assert huella != otp.huella("+51987654321", "482914", SECRETO)
    assert huella != otp.huella("+51987654321", "482913", b"otro-secreto")
    assert "482913" not in huella


def test_coincide_solo_con_el_codigo_correcto():
    guardada = otp.huella("+51987654321", "482913", SECRETO)
    assert otp.coincide(guardada, "+51987654321", "482913", SECRETO)
    assert not otp.coincide(guardada, "+51987654321", "000000", SECRETO)
    assert not otp.coincide(guardada, "+51999111222", "482913", SECRETO)


def test_el_codigo_vence_a_los_cinco_minutos():
    assert otp.vence_en(AHORA) == AHORA + timedelta(minutes=5)


# ------------------------------------------------------------------ reenvíos
def hace(**tiempo) -> datetime:
    return AHORA - timedelta(**tiempo)


def test_el_primer_codigo_sale_de_inmediato():
    assert otp.segundos_para_reenviar(AHORA, []) == 0


def test_hay_que_esperar_un_minuto_entre_codigos():
    assert otp.segundos_para_reenviar(AHORA, [hace(seconds=20)]) == 40
    assert otp.segundos_para_reenviar(AHORA, [hace(seconds=59)]) == 1
    assert otp.segundos_para_reenviar(AHORA, [hace(seconds=60)]) == 0


def test_la_espera_se_redondea_hacia_arriba():
    assert otp.segundos_para_reenviar(AHORA, [hace(seconds=59, milliseconds=500)]) == 1


def test_maximo_cinco_codigos_por_hora():
    cuatro = [hace(minutes=m) for m in (50, 40, 30, 20)]
    assert otp.segundos_para_reenviar(AHORA, cuatro) == 0

    cinco = [hace(minutes=m) for m in (50, 40, 30, 20, 10)]
    # El más antiguo se envió hace 50 minutos: faltan 10 para que salga de la hora.
    assert otp.segundos_para_reenviar(AHORA, cinco) == 10 * 60


def test_los_codigos_de_hace_mas_de_una_hora_no_cuentan():
    viejos = [hace(minutes=m) for m in (200, 180, 150, 120, 90, 61)]
    assert otp.segundos_para_reenviar(AHORA, viejos) == 0


def test_el_orden_de_los_envios_no_importa():
    cinco = [hace(minutes=m) for m in (10, 50, 30, 20, 40)]
    assert otp.segundos_para_reenviar(AHORA, cinco) == 10 * 60


# ------------------------------------------------------------------ perfil
@pytest.mark.parametrize(
    ("escrito", "limpio"),
    [("45871234", "45871234"), ("4587 1234", "45871234"), ("20512345678", "20512345678")],
)
def test_documento_dni_o_ruc(escrito, limpio):
    assert perfil.normalizar_documento(escrito) == limpio


@pytest.mark.parametrize("escrito", ["", "1234567", "123456789", "4587123A", "205123456789"])
def test_documento_invalido(escrito):
    with pytest.raises(DocumentoInvalido):
        perfil.normalizar_documento(escrito)


def test_el_perfil_esta_completo_con_nombre_y_documento():
    assert perfil.perfil_completo(nombre="Ana Mendoza", documento="41223344")
    assert not perfil.perfil_completo(nombre="Ana Mendoza", documento="")
    assert not perfil.perfil_completo(nombre="  ", documento="41223344")
