"""Pruebas del modelo Usuario. Estas sí usan la base de datos."""

import uuid

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError

from apps.comun.roles import Rol
from apps.cuentas.models import Usuario

pytestmark = pytest.mark.django_db


def test_el_modelo_de_usuario_del_proyecto_es_el_nuestro():
    assert get_user_model() is Usuario
    assert Usuario._meta.db_table == "usuarios"


def test_quien_entra_por_otp_no_tiene_contrasena():
    usuario = Usuario.objects.create_user("+51987654321", nombre="Christian Rojas")
    assert isinstance(usuario.id, uuid.UUID)
    assert usuario.rol == Rol.CLIENTE
    assert not usuario.has_usable_password()
    assert not usuario.is_staff
    assert usuario.creado_en is not None
    assert str(usuario) == "Christian Rojas"


def test_sin_nombre_se_muestra_el_celular():
    assert str(Usuario.objects.create_user("+51999111222")) == "+51999111222"


def test_el_celular_es_obligatorio_y_unico():
    with pytest.raises(ValueError):
        Usuario.objects.create_user("")
    Usuario.objects.create_user("+51987654321")
    with pytest.raises(IntegrityError):
        Usuario.objects.create_user("+51987654321")


def test_createsuperuser_crea_una_cuenta_de_operaciones():
    admin = Usuario.objects.create_superuser("+51900000001", "una-clave-larga-2026")
    assert admin.rol == Rol.OPS
    assert admin.is_staff and admin.is_superuser
    assert admin.check_password("una-clave-larga-2026")


def test_la_cuenta_de_administracion_exige_contrasena():
    with pytest.raises(ValueError):
        Usuario.objects.create_superuser("+51900000001")


def test_operaciones_entra_a_django_admin(client):
    admin = Usuario.objects.create_superuser("+51900000001", "una-clave-larga-2026")
    assert client.login(celular="+51900000001", password="una-clave-larga-2026")
    assert client.get("/admin/cuentas/usuario/").status_code == 200
    assert client.get(f"/admin/cuentas/usuario/{admin.id}/change/").status_code == 200


def test_la_migracion_pasa_a_operaciones_las_cuentas_de_administracion_antiguas():
    from importlib import import_module

    from django.apps import apps

    migracion = import_module("apps.cuentas.migrations.0004_superusuarios_son_operaciones")
    antigua = Usuario.objects.create_superuser(
        "+51900000001", "una-clave-larga-2026", rol="cliente"
    )
    un_cliente = Usuario.objects.create_user("+51900000002")
    un_tecnico = Usuario.objects.create_user("+51900000003", rol="tecnico")

    migracion.corregir(apps, None)

    roles = {u.celular: u.rol for u in Usuario.objects.all()}
    assert roles == {
        antigua.celular: "ops",
        un_cliente.celular: "cliente",  # a los demás no los toca
        un_tecnico.celular: "tecnico",
    }
