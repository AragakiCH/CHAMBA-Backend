"""Pruebas de la tabla parametros, del cotizador y de sus endpoints."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.comun.errores import Conflicto
from apps.precios import selectors, services
from apps.precios.dominio import PARAMETROS_DEL_SIMULADOR, ParametroInvalido
from apps.precios.dominio.claves import CLAVES, normalizar, valores_por_defecto
from apps.precios.models import Parametro

pytestmark = pytest.mark.django_db

COTIZAR = "/api/v1/precios/cotizar"
PARAMETROS = "/api/v1/precios/parametros"


@pytest.fixture
def ops(sesion_de):
    cliente, usuario = sesion_de("+51900000009", rol="ops")
    cliente.usuario = usuario
    return cliente


@pytest.fixture
def tecnico_de_nivel(sesion_de):
    """Cliente HTTP de un técnico con ese nivel."""
    from apps.tecnicos.models import Tecnico

    def _crear(nivel: str, celular: str = "+51987654321"):
        cliente, usuario = sesion_de(celular, rol="tecnico")
        Tecnico.objects.create(usuario=usuario, nivel=nivel, estado="activo")
        return cliente

    return _crear


# ------------------------------------------------------------------ carga inicial
def test_la_migracion_carga_los_parametros_del_simulador():
    assert selectors.version_vigente() == 1
    assert selectors.parametros_vigentes() == PARAMETROS_DEL_SIMULADOR


def test_lo_cargado_coincide_con_el_catalogo_de_claves():
    """Si se agrega una clave al catálogo, hace falta una migración que cargue su valor."""
    esperado = {
        nombre: normalizar(nombre, texto) for nombre, texto in valores_por_defecto().items()
    }
    assert selectors.valores_de(1) == esperado


# ------------------------------------------------------------------ versiones
def test_editar_crea_una_version_nueva_solo_con_lo_que_cambia(ops):
    parametros = services.editar_parametros(
        cambios={"markup_pro": "0.12", "igv": "0.18"}, editado_por=ops.usuario
    )

    assert parametros.version == 2
    assert parametros.markup["pro"] == Decimal("0.12")
    # El IGV venía igual: no se guarda otra fila.
    filas = Parametro.objects.filter(version=2)
    assert [(f.clave, f.valor, f.editado_por) for f in filas] == [
        ("markup_pro", "0.12", ops.usuario)
    ]
    assert selectors.parametros_vigentes() == parametros


def test_las_versiones_anteriores_no_cambian(ops):
    """Una oferta cotizada con la versión 1 se puede volver a calcular igual."""
    services.editar_parametros(cambios={"markup_base": "0.25"}, editado_por=ops.usuario)
    services.editar_parametros(cambios={"igv": "0.16"}, editado_por=ops.usuario)

    assert selectors.parametros_de(1) == PARAMETROS_DEL_SIMULADOR
    v2, v3 = selectors.parametros_de(2), selectors.parametros_de(3)
    assert (v2.markup["base"], v2.igv) == (Decimal("0.25"), Decimal("0.18"))
    assert (v3.markup["base"], v3.igv) == (Decimal("0.25"), Decimal("0.16"))


def test_el_mismo_valor_escrito_distinto_no_es_un_cambio(ops):
    with pytest.raises(ParametroInvalido, match="Ningún valor cambia"):
        services.editar_parametros(
            cambios={"markup_base": "0.200", "fraccionar_boletas": "Sí"}, editado_por=ops.usuario
        )
    assert selectors.ultima_version() == 1


@pytest.mark.parametrize(
    "cambios",
    [
        {"igv": "18"},
        {"tope_boleta": "700.50"},
        {"comision_secreta": "0.5"},
        {"nrus_tramo_2_hasta": "100"},  # quedaría por debajo de la categoría 1
    ],
)
def test_un_valor_invalido_no_crea_version(ops, cambios):
    with pytest.raises(ParametroInvalido):
        services.editar_parametros(cambios=cambios, editado_por=ops.usuario)
    assert selectors.ultima_version() == 1


def test_un_cambio_programado_no_rige_hasta_su_fecha(ops):
    mañana = timezone.now() + timedelta(days=1)
    services.editar_parametros(
        cambios={"markup_base": "0.25"}, editado_por=ops.usuario, vigente_desde=mañana
    )

    assert selectors.ultima_version() == 2
    assert selectors.version_vigente() == 1  # hoy todavía se cotiza con la 1
    assert selectors.version_vigente(mañana + timedelta(minutes=1)) == 2


def test_la_vigencia_no_retrocede(ops):
    mañana = timezone.now() + timedelta(days=1)
    services.editar_parametros(
        cambios={"markup_base": "0.25"}, editado_por=ops.usuario, vigente_desde=mañana
    )
    with pytest.raises(Conflicto):
        services.editar_parametros(cambios={"igv": "0.16"}, editado_por=ops.usuario)


# ------------------------------------------------------------------ API de parámetros
def test_operaciones_ve_los_parametros_vigentes(ops):
    cuerpo = ops.get(PARAMETROS).json()
    assert cuerpo["version"] == 1
    assert [p["nombre"] for p in cuerpo["parametros"]] == list(CLAVES)
    igv = cuerpo["parametros"][0]
    assert igv == {"nombre": "igv", "tipo": "tasa", "descripcion": "IGV", "valor": "0.18"}


def test_operaciones_edita_los_parametros(ops):
    respuesta = ops.post(PARAMETROS, {"cambios": {"markup_elite": "0.08"}}, format="json")
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["version"] == 2
    valores = {p["nombre"]: p["valor"] for p in cuerpo["parametros"]}
    assert valores["markup_elite"] == "0.08"
    assert valores["markup_base"] == "0.2"


def test_editar_con_un_valor_invalido_responde_422(ops):
    respuesta = ops.post(PARAMETROS, {"cambios": {"igv": "18"}}, format="json")
    assert respuesta.status_code == 422
    assert respuesta.json()["codigo"] == "parametro_invalido"


@pytest.mark.parametrize("rol", ["cliente", "tecnico", "admin_b2b"])
def test_solo_operaciones_toca_los_parametros(sesion_de, rol):
    cliente, _ = sesion_de(rol=rol)
    assert cliente.get(PARAMETROS).status_code == 403
    assert cliente.post(PARAMETROS, {"cambios": {"igv": "0.5"}}, format="json").status_code == 403
    assert selectors.ultima_version() == 1


# ------------------------------------------------------------------ cotizador
def test_un_tecnico_cotiza_con_su_propio_nivel(tecnico_de_nivel):
    cliente = tecnico_de_nivel("base")
    respuesta = cliente.post(COTIZAR, {"neto": 10_000})

    assert respuesta.status_code == 200
    # S/ 100 de neto: comisión 20 % = S/ 20, IGV sobre la comisión = S/ 3.60.
    assert respuesta.json() == {
        "neto": 10_000,
        "tarifa": 2_000,
        "fiscal": 0,
        "igv": 360,
        "total": 12_360,
        "detraccion": 0,
        "markup": "0.2000",
        "nivel": "base",
        "modo": "b2c",
        "parametros_version": 1,
    }


def test_el_tecnico_no_elige_con_que_nivel_cotiza(tecnico_de_nivel):
    cliente = tecnico_de_nivel("base")
    cuerpo = cliente.post(COTIZAR, {"neto": 10_000, "nivel": "elite"}).json()
    assert (cuerpo["nivel"], cuerpo["tarifa"]) == ("base", 2_000)


@pytest.mark.parametrize(("nivel", "tarifa"), [("base", 2_000), ("pro", 1_500), ("elite", 1_000)])
def test_cada_nivel_paga_su_comision(tecnico_de_nivel, nivel, tarifa):
    cuerpo = tecnico_de_nivel(nivel).post(COTIZAR, {"neto": 10_000}).json()
    assert cuerpo["tarifa"] == tarifa


def test_cotizar_en_modo_psi_incluye_costo_fiscal_y_detraccion(tecnico_de_nivel):
    cuerpo = tecnico_de_nivel("pro").post(COTIZAR, {"neto": 100_000, "modo": "psi"}).json()
    assert cuerpo["modo"] == "psi"
    assert cuerpo["fiscal"] > 0
    assert cuerpo["detraccion"] > 0  # el total supera S/ 700
    assert cuerpo["total"] == cuerpo["neto"] + cuerpo["tarifa"] + cuerpo["fiscal"] + cuerpo["igv"]


def test_operaciones_cotiza_indicando_el_nivel(ops):
    cuerpo = ops.post(COTIZAR, {"neto": 10_000, "nivel": "elite"}).json()
    assert (cuerpo["nivel"], cuerpo["tarifa"], cuerpo["total"]) == ("elite", 1_000, 11_180)

    sin_nivel = ops.post(COTIZAR, {"neto": 10_000})
    assert sin_nivel.status_code == 422


def test_la_cotizacion_usa_los_parametros_vigentes(tecnico_de_nivel, ops):
    cliente = tecnico_de_nivel("base")
    ops.post(PARAMETROS, {"cambios": {"markup_base": "0.25"}}, format="json")
    cuerpo = cliente.post(COTIZAR, {"neto": 10_000}).json()
    assert (cuerpo["tarifa"], cuerpo["parametros_version"]) == (2_500, 2)


def test_un_cliente_no_cotiza(sesion_de, cliente_http):
    cliente, _ = sesion_de()
    assert cliente.post(COTIZAR, {"neto": 10_000}).status_code == 403
    assert cliente_http.post(COTIZAR, {"neto": 10_000}).status_code == 401


@pytest.mark.parametrize("neto", [-1, "cien", None])
def test_el_neto_debe_ser_un_entero_sin_signo(tecnico_de_nivel, neto):
    respuesta = tecnico_de_nivel("base").post(COTIZAR, {"neto": neto}, format="json")
    assert respuesta.status_code == 400
