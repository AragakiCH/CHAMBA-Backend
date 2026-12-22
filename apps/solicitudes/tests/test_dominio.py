"""Pruebas de la máquina de estados y sus guardas. No tocan la base de datos."""

from datetime import UTC, datetime, timedelta

import pytest

from apps.comun.roles import Rol
from apps.solicitudes.dominio import reglas
from apps.solicitudes.dominio.errores import (
    AmpliacionPendiente,
    FaltanFotosDeCierre,
    FueraDelDomicilio,
    MotivoObligatorio,
    NoEsPrecioFijo,
    RolNoAutorizado,
    TransicionInvalida,
)
from apps.solicitudes.dominio.estados import (
    ESTADOS_ABIERTOS,
    ESTADOS_EN_CURSO,
    ESTADOS_FINALES,
    SISTEMA,
    TRANSICIONES,
    Accion,
    Estado,
    ResultadoDisputa,
    accion_de_resolucion,
    acciones_disponibles,
    siguiente,
)

E, A = Estado, Accion


# ------------------------------------------------------------------ la tabla completa
# Las flechas del diagrama de estados del documento técnico, una por una.
FLECHAS_DEL_DOCUMENTO = {
    (E.PUBLICADA, E.CON_OFERTAS),  # primera oferta
    (E.PUBLICADA, E.ASIGNADA),  # precio fijo aceptado
    (E.CON_OFERTAS, E.ASIGNADA),  # cliente elige
    (E.ASIGNADA, E.EN_CAMINO),  # técnico sale
    (E.EN_CAMINO, E.LLEGO),  # GPS en el domicilio
    (E.LLEGO, E.EN_TRABAJO),  # código de 4 dígitos
    (E.EN_TRABAJO, E.EN_TRABAJO),  # ampliación
    (E.PUBLICADA, E.EXPIRADA),  # 24 h sin ofertas
    (E.EN_TRABAJO, E.TERMINADO),  # fotos de cierre
    (E.TERMINADO, E.CONFIRMADO),  # paga, o 24 h sin reclamo
    (E.TERMINADO, E.EN_DISPUTA),  # no conforme
    (E.EN_DISPUTA, E.CONFIRMADO),  # Ops cobra total o parcial
    (E.EN_DISPUTA, E.CANCELADA),  # Ops anula el cobro
    # cancelar: desde cualquier estado anterior a terminado
    (E.PUBLICADA, E.CANCELADA),
    (E.CON_OFERTAS, E.CANCELADA),
    (E.ASIGNADA, E.CANCELADA),
    (E.EN_CAMINO, E.CANCELADA),
    (E.LLEGO, E.CANCELADA),
    (E.EN_TRABAJO, E.CANCELADA),
}


def test_la_tabla_tiene_las_flechas_del_documento_y_una_mas():
    flechas = {(origen, t.destino) for (origen, _), t in TRANSICIONES.items()}
    # La única que no está en el diagrama: seguir ofertando cuando ya hay ofertas.
    assert flechas == FLECHAS_DEL_DOCUMENTO | {(E.CON_OFERTAS, E.CON_OFERTAS)}


def test_hay_once_estados():
    assert len(Estado) == 11


def test_de_un_estado_final_no_se_sale():
    for estado in ESTADOS_FINALES:
        for accion in Accion:
            assert (estado, accion) not in TRANSICIONES


def test_todo_estado_no_final_tiene_salida():
    for estado in set(Estado) - ESTADOS_FINALES:
        assert any(origen == estado for origen, _ in TRANSICIONES)


def test_los_grupos_de_estados_no_se_pisan():
    assert not ESTADOS_ABIERTOS & ESTADOS_EN_CURSO
    assert not ESTADOS_EN_CURSO & ESTADOS_FINALES
    assert ESTADOS_ABIERTOS | ESTADOS_EN_CURSO | ESTADOS_FINALES | {E.EN_DISPUTA} == set(Estado)


# ------------------------------------------------------------------ el camino feliz
def test_camino_completo_de_un_servicio():
    pasos = [
        (A.OFERTAR, Rol.TECNICO, E.CON_OFERTAS),
        (A.ELEGIR, Rol.CLIENTE, E.ASIGNADA),
        (A.SALIR, Rol.TECNICO, E.EN_CAMINO),
        (A.LLEGAR, Rol.TECNICO, E.LLEGO),
        (A.INICIAR, Rol.TECNICO, E.EN_TRABAJO),
        (A.AMPLIAR, Rol.TECNICO, E.EN_TRABAJO),
        (A.TERMINAR, Rol.TECNICO, E.TERMINADO),
        (A.CONFIRMAR, Rol.CLIENTE, E.CONFIRMADO),
    ]
    estado = E.PUBLICADA
    for accion, rol, esperado in pasos:
        estado = siguiente(estado, accion, rol)
        assert estado == esperado
    assert estado in ESTADOS_FINALES


def test_precio_fijo_salta_la_subasta():
    assert siguiente(E.PUBLICADA, A.ACEPTAR_PRECIO_FIJO, Rol.TECNICO) == E.ASIGNADA


def test_los_valores_tambien_llegan_como_texto():
    assert siguiente("publicada", "ofertar", "tecnico") == E.CON_OFERTAS


# ------------------------------------------------------------------ quién puede qué
def test_solo_un_tecnico_oferta():
    for rol in (Rol.CLIENTE, Rol.ADMIN_B2B, Rol.OPS, SISTEMA):
        with pytest.raises(RolNoAutorizado):
            siguiente(E.PUBLICADA, A.OFERTAR, rol)


def test_el_tecnico_no_elige_su_propia_oferta():
    with pytest.raises(RolNoAutorizado):
        siguiente(E.CON_OFERTAS, A.ELEGIR, Rol.TECNICO)


@pytest.mark.parametrize("accion", [A.ELEGIR, A.CONFIRMAR, A.DISPUTAR, A.CANCELAR])
def test_la_administradora_puede_lo_mismo_que_el_cliente(accion):
    for (estado, accion_de_la_fila), transicion in TRANSICIONES.items():
        if accion_de_la_fila == accion:
            assert (Rol.CLIENTE in transicion.roles) == (Rol.ADMIN_B2B in transicion.roles)
            assert siguiente(estado, accion, Rol.ADMIN_B2B) == transicion.destino


def test_solo_el_reloj_expira_una_solicitud():
    assert siguiente(E.PUBLICADA, A.EXPIRAR, SISTEMA) == E.EXPIRADA
    for rol in Rol:
        with pytest.raises(RolNoAutorizado):
            siguiente(E.PUBLICADA, A.EXPIRAR, rol)


def test_el_reloj_confirma_por_conformidad_tacita():
    assert siguiente(E.TERMINADO, A.CONFIRMAR, SISTEMA) == E.CONFIRMADO


def test_el_tecnico_no_confirma_su_propio_trabajo():
    with pytest.raises(RolNoAutorizado):
        siguiente(E.TERMINADO, A.CONFIRMAR, Rol.TECNICO)


def test_solo_operaciones_resuelve_una_disputa():
    assert siguiente(E.EN_DISPUTA, A.RESOLVER_CON_COBRO, Rol.OPS) == E.CONFIRMADO
    assert siguiente(E.EN_DISPUTA, A.RESOLVER_SIN_COBRO, Rol.OPS) == E.CANCELADA
    for rol in (Rol.CLIENTE, Rol.TECNICO, Rol.ADMIN_B2B, SISTEMA):
        with pytest.raises(RolNoAutorizado):
            siguiente(E.EN_DISPUTA, A.RESOLVER_CON_COBRO, rol)


def test_la_resolucion_de_la_disputa_decide_la_accion():
    assert accion_de_resolucion(ResultadoDisputa.TOTAL) == A.RESOLVER_CON_COBRO
    assert accion_de_resolucion(ResultadoDisputa.PARCIAL) == A.RESOLVER_CON_COBRO
    assert accion_de_resolucion("nulo") == A.RESOLVER_SIN_COBRO


# ------------------------------------------------------------------ cancelar
@pytest.mark.parametrize(
    "estado", [E.PUBLICADA, E.CON_OFERTAS, E.ASIGNADA, E.EN_CAMINO, E.LLEGO, E.EN_TRABAJO]
)
def test_se_cancela_desde_cualquier_estado_anterior_a_terminado(estado):
    for rol in (Rol.CLIENTE, Rol.ADMIN_B2B, Rol.OPS):
        assert siguiente(estado, A.CANCELAR, rol) == E.CANCELADA


@pytest.mark.parametrize("estado", [E.TERMINADO, E.EN_DISPUTA, *ESTADOS_FINALES])
def test_desde_terminado_ya_no_se_cancela(estado):
    with pytest.raises(TransicionInvalida):
        siguiente(estado, A.CANCELAR, Rol.CLIENTE)


def test_el_tecnico_solo_cancela_despues_del_match():
    for estado in ESTADOS_ABIERTOS:
        with pytest.raises(RolNoAutorizado):
            siguiente(estado, A.CANCELAR, Rol.TECNICO)
    for estado in (E.ASIGNADA, E.EN_CAMINO, E.LLEGO, E.EN_TRABAJO):
        assert siguiente(estado, A.CANCELAR, Rol.TECNICO) == E.CANCELADA


def test_cancelar_tras_el_match_tiene_costo():
    assert reglas.es_cancelacion_tras_match(E.EN_CAMINO)
    assert not reglas.es_cancelacion_tras_match(E.CON_OFERTAS)


# ------------------------------------------------------------------ errores
def test_no_se_saltan_pasos():
    with pytest.raises(TransicionInvalida) as error:
        siguiente(E.ASIGNADA, A.TERMINAR, Rol.TECNICO)
    assert error.value.codigo == "transicion_invalida"
    assert error.value.detalles == {"estado": "asignada", "accion": "terminar"}


def test_el_error_de_rol_dice_quien_y_que():
    with pytest.raises(RolNoAutorizado) as error:
        siguiente(E.CON_OFERTAS, A.ELEGIR, Rol.TECNICO)
    assert error.value.codigo == "rol_no_autorizado"
    assert error.value.detalles["rol"] == "tecnico"


def test_estado_o_accion_que_no_existen():
    with pytest.raises(ValueError):
        siguiente("pausada", A.CANCELAR, Rol.CLIENTE)
    with pytest.raises(ValueError):
        siguiente(E.PUBLICADA, "teletransportar", Rol.CLIENTE)


# ------------------------------------------------------------------ acciones disponibles
def test_acciones_disponibles_para_cada_rol():
    assert acciones_disponibles(E.CON_OFERTAS, Rol.CLIENTE) == {A.ELEGIR, A.CANCELAR}
    assert acciones_disponibles(E.CON_OFERTAS, Rol.TECNICO) == {A.OFERTAR}
    assert acciones_disponibles(E.TERMINADO, Rol.CLIENTE) == {A.CONFIRMAR, A.DISPUTAR}
    assert acciones_disponibles(E.TERMINADO, Rol.TECNICO) == set()
    assert acciones_disponibles(E.CONFIRMADO, Rol.OPS) == set()


# ------------------------------------------------------------------ código de llegada
def test_el_codigo_generado_tiene_cuatro_digitos():
    for _ in range(200):
        codigo = reglas.generar_codigo_de_llegada()
        assert len(codigo) == 4
        assert codigo.isdigit()


def test_el_codigo_se_compara_sin_espacios():
    assert reglas.codigo_coincide("4821", "4821")
    assert reglas.codigo_coincide("4821", "48 21")
    assert reglas.codigo_coincide("0482", " 0482 ")
    assert not reglas.codigo_coincide("4821", "4822")
    assert not reglas.codigo_coincide("4821", "")
    assert not reglas.codigo_coincide("0482", "482")


def test_el_codigo_se_bloquea_al_quinto_intento_fallido():
    assert not reglas.codigo_bloqueado(0)
    assert not reglas.codigo_bloqueado(4)
    assert reglas.codigo_bloqueado(5)
    assert reglas.codigo_bloqueado(9)


# ------------------------------------------------------------------ geocerca
# Parque Kennedy, Miraflores.
LAT, LON = -12.1211, -77.0297
UN_METRO_EN_GRADOS = 1 / 111_195  # hacia el norte


def test_distancia_entre_dos_puntos_conocidos():
    # Parque Kennedy -> Plaza de Armas de Lima: unos 8.4 km en línea recta.
    distancia = reglas.distancia_en_metros(LAT, LON, -12.0464, -77.0428)
    assert 8_300 < distancia < 8_500
    assert reglas.distancia_en_metros(LAT, LON, LAT, LON) == 0


def test_a_80_metros_la_llegada_vale_como_en_el_simulador():
    reglas.exigir_llegada_al_domicilio(
        lat_tecnico=LAT + 80 * UN_METRO_EN_GRADOS,
        lon_tecnico=LON,
        lat_domicilio=LAT,
        lon_domicilio=LON,
    )


def test_a_300_metros_todavia_no_llego():
    with pytest.raises(FueraDelDomicilio) as error:
        reglas.exigir_llegada_al_domicilio(
            lat_tecnico=LAT + 300 * UN_METRO_EN_GRADOS,
            lon_tecnico=LON,
            lat_domicilio=LAT,
            lon_domicilio=LON,
        )
    assert error.value.detalles["distancia_m"] == 300


# ------------------------------------------------------------------ versiones y otras guardas
def test_la_version_sube_de_uno_en_uno():
    assert reglas.siguiente_version(1) == 2


def test_aceptar_directo_solo_en_precio_fijo():
    reglas.exigir_precio_fijo(es_precio_fijo=True)
    with pytest.raises(NoEsPrecioFijo):
        reglas.exigir_precio_fijo(es_precio_fijo=False)


def test_para_terminar_hacen_falta_fotos_y_ninguna_ampliacion_pendiente():
    reglas.exigir_cierre_completo(fotos_de_cierre=1, ampliaciones_pendientes=0)
    with pytest.raises(FaltanFotosDeCierre):
        reglas.exigir_cierre_completo(fotos_de_cierre=0, ampliaciones_pendientes=0)
    with pytest.raises(AmpliacionPendiente):
        reglas.exigir_cierre_completo(fotos_de_cierre=2, ampliaciones_pendientes=1)


def test_la_disputa_exige_motivo():
    assert reglas.exigir_motivo("  Trabajo incompleto ") == "Trabajo incompleto"
    for vacio in ("", "   ", None):
        with pytest.raises(MotivoObligatorio):
            reglas.exigir_motivo(vacio)


# ------------------------------------------------------------------ relojes
def test_los_dos_relojes_son_de_24_horas():
    ahora = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)
    assert reglas.expira_en(ahora) == ahora + timedelta(hours=24)
    assert reglas.se_autoconfirma_en(ahora) == ahora + timedelta(hours=24)


# ------------------------------------------------------------------ lo que escribe el cliente
def test_el_detalle_es_obligatorio_y_va_sin_datos_de_contacto():
    from apps.comun.contacto import ContactoNoPermitido
    from apps.solicitudes.dominio.errores import DetalleRequerido

    assert reglas.exigir_detalle("  Fuga bajo el lavadero ") == "Fuga bajo el lavadero"
    for vacio in ("", "   ", None):
        with pytest.raises(DetalleRequerido):
            reglas.exigir_detalle(vacio)
    with pytest.raises(ContactoNoPermitido):
        reglas.exigir_detalle("Fuga en la cocina, llámame al 987654321")


def test_sin_ventana_es_lo_antes_posible():
    assert reglas.limpiar_ventana(None) == "lo antes posible"
    assert reglas.limpiar_ventana("   ") == "lo antes posible"
    assert reglas.limpiar_ventana(" jue 15 ·  Mañana (8-12) ") == "jue 15 · Mañana (8-12)"


@pytest.mark.parametrize("estado", list(Estado))
def test_la_solicitud_solo_se_actualiza_mientras_recibe_ofertas(estado):
    from apps.solicitudes.dominio.errores import SolicitudNoEditable

    if estado in (Estado.PUBLICADA, Estado.CON_OFERTAS):
        reglas.exigir_editable(estado)
    else:
        with pytest.raises(SolicitudNoEditable):
            reglas.exigir_editable(estado)


# ------------------------------------------------------------------ fotos
@pytest.mark.parametrize(
    ("momento", "rol", "estado", "se_puede"),
    [
        ("problema", "cliente", "publicada", True),
        ("problema", "cliente", "con_ofertas", True),
        ("problema", "cliente", "asignada", False),  # ya hay técnico: no se cambia el pedido
        ("problema", "tecnico", "publicada", False),
        ("antes", "tecnico", "llego", True),
        ("antes", "tecnico", "en_trabajo", True),
        ("antes", "tecnico", "en_camino", False),  # todavía no llega
        ("antes", "cliente", "en_trabajo", False),
        ("despues", "tecnico", "en_trabajo", True),
        ("despues", "tecnico", "llego", False),  # aún no empieza
        ("despues", "tecnico", "terminado", False),
    ],
)
def test_cada_foto_tiene_su_actor_y_su_momento(momento, rol, estado, se_puede):
    from apps.solicitudes.dominio import fotos
    from apps.solicitudes.dominio.errores import FotoNoPermitida

    if se_puede:
        fotos.exigir_momento_permitido(momento, rol=rol, estado=estado)
    else:
        with pytest.raises(FotoNoPermitida):
            fotos.exigir_momento_permitido(momento, rol=rol, estado=estado)


def test_hay_un_maximo_de_fotos_por_envio():
    from apps.solicitudes.dominio import fotos
    from apps.solicitudes.dominio.errores import DemasiadasFotos

    fotos.exigir_cantidad(0)
    fotos.exigir_cantidad(fotos.MAX_FOTOS_POR_ENVIO)
    with pytest.raises(DemasiadasFotos):
        fotos.exigir_cantidad(fotos.MAX_FOTOS_POR_ENVIO + 1)


def test_que_fotos_ve_un_tecnico():
    from apps.solicitudes.dominio import fotos

    # Antes del match: solo las del problema, y solo mientras la solicitud está abierta.
    assert fotos.visible_en_el_radar("problema", "publicada") is True
    assert fotos.visible_en_el_radar("problema", "con_ofertas") is True
    assert fotos.visible_en_el_radar("problema", "asignada") is False
    assert fotos.visible_en_el_radar("despues", "con_ofertas") is False
    # El asignado: todas mientras el servicio sigue en curso; después ya no.
    assert fotos.visible_para_el_tecnico_asignado("en_trabajo") is True
    assert fotos.visible_para_el_tecnico_asignado("terminado") is True
    assert fotos.visible_para_el_tecnico_asignado("en_disputa") is True
    assert fotos.visible_para_el_tecnico_asignado("confirmado") is False
    assert fotos.visible_para_el_tecnico_asignado("cancelada") is False


# ------------------------------------------------------------------ zona
@pytest.mark.parametrize(
    ("a", "b", "misma"),
    [
        ("Lince", "lince", True),
        ("Jesús María", "jesus maria", True),
        ("  San   Isidro ", "San Isidro", True),
        ("Breña", "BREÑA", True),
        ("Lince", "Miraflores", False),
        ("", "", False),  # sin distrito no hay zona
        ("Lince", "", False),
    ],
)
def test_misma_zona_compara_sin_tildes_ni_mayusculas(a, b, misma):
    from apps.solicitudes.dominio import zona

    assert zona.misma_zona(a, b) is misma
