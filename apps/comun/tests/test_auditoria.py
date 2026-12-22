"""Pruebas del rastro de las acciones de Operaciones."""

from types import SimpleNamespace

from apps.comun import auditoria


def test_anota_quien_hizo_que_y_sobre_que(rastro):
    olga = SimpleNamespace(id="u-1")
    tecnico = SimpleNamespace(id="t-9")
    auditoria.registrar("tecnico.nivel", por=olga, objeto=tecnico, de="base", a="pro")
    assert rastro == ["tecnico.nivel por=u-1 objeto=SimpleNamespace:t-9 de=base a=pro"]


def test_lo_que_hace_el_sistema_tambien_queda_anotado(rastro):
    auditoria.registrar("parametros.editar", por=None, objeto="v2")
    assert rastro == ["parametros.editar por=sistema objeto=v2"]
