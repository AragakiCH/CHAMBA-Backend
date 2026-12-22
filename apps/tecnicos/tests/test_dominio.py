"""Pruebas del dominio de técnicos. Python puro: no usan base de datos ni Django."""

import pytest

from apps.tecnicos.dominio import examen, oficios, requisitos, ruc
from apps.tecnicos.dominio.errores import (
    EstadoNoPermite,
    OficiosInvalidos,
    RucInvalido,
    TipoDeDocumentoInvalido,
)
from apps.tecnicos.dominio.estados import (
    AccionDeOps,
    EstadoTecnico,
    puede_conectarse,
    siguiente,
    suspende_por_strikes,
)

APROBADO, PENDIENTE, RECHAZADO = "aprobado", "pendiente", "rechazado"


# ------------------------------------------------------------------ estados
@pytest.mark.parametrize(
    ("estado", "accion", "destino"),
    [
        ("revision", "aprobar", "activo"),
        ("revision", "rechazar", "rechazado"),
        ("activo", "suspender", "suspendido"),
        ("suspendido", "reactivar", "activo"),
    ],
)
def test_transiciones_permitidas(estado, accion, destino):
    assert siguiente(estado, accion) == EstadoTecnico(destino)


@pytest.mark.parametrize(
    ("estado", "accion"),
    [
        ("activo", "aprobar"),  # ya está aprobado
        ("revision", "suspender"),  # todavía no trabaja
        ("revision", "reactivar"),
        ("activo", "rechazar"),
        ("rechazado", "aprobar"),  # un rechazo es definitivo
        ("suspendido", "suspender"),
    ],
)
def test_transiciones_que_no_existen(estado, accion):
    with pytest.raises(EstadoNoPermite) as error:
        siguiente(estado, accion)
    assert error.value.detalles == {"estado": estado, "accion": accion}


def test_toda_accion_sale_de_al_menos_un_estado():
    from apps.tecnicos.dominio.estados import TRANSICIONES

    assert {accion for _, accion in TRANSICIONES} == set(AccionDeOps)


def test_el_tercer_strike_suspende():
    assert [suspende_por_strikes(n) for n in (0, 1, 2, 3, 4)] == [False, False, False, True, True]


def test_solo_un_tecnico_activo_puede_conectarse():
    assert [e for e in EstadoTecnico if puede_conectarse(e)] == [EstadoTecnico.ACTIVO]


# ------------------------------------------------------------------ requisitos
def pendientes(documentos=None, *, oficios=1, fotos=3, mandato=True, para_aprobar=False):
    return requisitos.requisitos_pendientes(
        documentos=documentos or {},
        oficios=oficios,
        fotos=fotos,
        mandato_sunat=mandato,
        para_aprobar=para_aprobar,
    )


TODO_SUBIDO = {"dni": PENDIENTE, "selfie": PENDIENTE, "antecedentes": PENDIENTE, "examen": APROBADO}
TODO_APROBADO = {"dni": APROBADO, "selfie": APROBADO, "antecedentes": APROBADO, "examen": APROBADO}


def test_a_un_tecnico_recien_registrado_le_falta_todo():
    assert pendientes(fotos=0, mandato=False) == [
        "subir_dni",
        "subir_selfie",
        "subir_antecedentes",
        "subir_fotos_de_evidencia",
        "aprobar_examen",
        "firmar_mandato_sunat",
    ]


def test_al_tecnico_no_le_falta_nada_cuando_ya_presento_todo():
    assert pendientes(TODO_SUBIDO) == []


def test_operaciones_ademas_exige_revisar_cada_documento():
    assert pendientes(TODO_SUBIDO, para_aprobar=True) == [
        "revisar_dni",
        "revisar_selfie",
        "revisar_antecedentes",
    ]
    assert pendientes(TODO_APROBADO, para_aprobar=True) == []


def test_un_documento_rechazado_se_sube_de_nuevo():
    documentos = {**TODO_APROBADO, "selfie": RECHAZADO}
    assert pendientes(documentos) == ["subir_selfie"]
    assert pendientes(documentos, para_aprobar=True) == ["subir_selfie"]


def test_se_piden_tres_fotos_de_evidencia():
    assert pendientes(TODO_APROBADO, fotos=2) == ["subir_fotos_de_evidencia"]
    assert pendientes(TODO_APROBADO, fotos=3) == []


def test_sin_oficios_ni_examen_ni_mandato_no_esta_completo():
    documentos = {**TODO_APROBADO, "examen": PENDIENTE}
    assert pendientes(documentos, oficios=0, mandato=False) == [
        "elegir_oficios",
        "aprobar_examen",
        "firmar_mandato_sunat",
    ]


def test_formatos_de_cada_documento():
    assert requisitos.formatos_de("selfie") == ("jpg", "png")  # una selfie no es un PDF
    assert "pdf" in requisitos.formatos_de("antecedentes")
    assert "pdf" in requisitos.formatos_de("dni")


@pytest.mark.parametrize("tipo", ["examen", "pasaporte", ""])
def test_el_examen_y_los_tipos_desconocidos_no_se_suben(tipo):
    with pytest.raises(TipoDeDocumentoInvalido):
        requisitos.formatos_de(tipo)


# ------------------------------------------------------------------ RUC 10
def test_digito_verificador_de_un_ruc_conocido():
    # 20100047218 es el RUC del Banco de Crédito del Perú.
    assert ruc.digito_verificador("2010004721") == 8


def test_ruc10_de_un_dni():
    numero = ruc.ruc10_de("45871234")
    assert numero.startswith("1045871234")
    assert len(numero) == 11
    assert ruc.validar_ruc10(numero, dni="45871234") == numero


def test_el_ruc_se_acepta_con_espacios_o_guiones():
    numero = ruc.ruc10_de("45871234")
    escrito = f"{numero[:2]} {numero[2:10]}-{numero[10]}"
    assert ruc.validar_ruc10(escrito, dni="45871234") == numero


def test_rechaza_un_ruc_con_el_digito_verificador_cambiado():
    numero = ruc.ruc10_de("45871234")
    cambiado = numero[:10] + str((int(numero[10]) + 1) % 10)
    with pytest.raises(RucInvalido):
        ruc.validar_ruc10(cambiado, dni="45871234")


@pytest.mark.parametrize("texto", ["", "123", "1045871234", "10458712345678", "1045871234A"])
def test_rechaza_lo_que_no_tiene_11_digitos(texto):
    with pytest.raises(RucInvalido):
        ruc.validar_ruc10(texto, dni="45871234")


def test_rechaza_un_ruc_de_empresa():
    with pytest.raises(RucInvalido, match="RUC 10"):
        ruc.validar_ruc10("20100047218", dni="10004721")


def test_rechaza_el_ruc_de_otra_persona():
    with pytest.raises(RucInvalido, match="no corresponde"):
        ruc.validar_ruc10(ruc.ruc10_de("45871234"), dni="41223344")


# ------------------------------------------------------------------ oficios
def test_los_oficios_conservan_el_orden_y_pierden_los_repetidos():
    assert oficios.validar_oficios(["gasfiteria", "electricidad", "gasfiteria"]) == [
        "gasfiteria",
        "electricidad",
    ]


def test_hay_que_elegir_al_menos_un_oficio():
    with pytest.raises(OficiosInvalidos):
        oficios.validar_oficios([])


def test_no_mas_de_tres_oficios():
    oficios.validar_oficios(["a", "b", "c"])
    with pytest.raises(OficiosInvalidos):
        oficios.validar_oficios(["a", "b", "c", "d"])


# ------------------------------------------------------------------ examen
CORRECTAS = [pregunta.correcta for pregunta in examen.PREGUNTAS]


def test_el_examen_se_aprueba_con_todas_correctas():
    assert examen.aprobado(CORRECTAS) is True


@pytest.mark.parametrize("posicion", range(len(examen.PREGUNTAS)))
def test_una_sola_respuesta_mala_desaprueba(posicion):
    respuestas = list(CORRECTAS)
    respuestas[posicion] = (respuestas[posicion] + 1) % 3
    assert examen.aprobado(respuestas) is False


def test_respuestas_de_mas_o_de_menos_desaprueban():
    assert examen.aprobado(CORRECTAS[:-1]) is False
    assert examen.aprobado([*CORRECTAS, 0]) is False
    assert examen.aprobado([]) is False


def test_cada_pregunta_tiene_su_respuesta_entre_las_opciones():
    for pregunta in examen.PREGUNTAS:
        assert 0 <= pregunta.correcta < len(pregunta.opciones)
