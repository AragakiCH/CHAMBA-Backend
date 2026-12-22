"""Pruebas de los permisos por rol."""

import pytest
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory, force_authenticate
from rest_framework.views import APIView

from apps.comun.permisos import EsCliente, EsOps, EsTecnico, solo_roles
from apps.comun.roles import Rol
from apps.cuentas.models import Usuario

pytestmark = pytest.mark.django_db


def responder_con(permiso, usuario=None) -> int:
    """Código HTTP de una vista protegida con ese permiso, para ese usuario."""

    class Vista(APIView):
        permission_classes = [permiso]

        def get(self, request):
            return Response({"ok": True})

    peticion = APIRequestFactory().get("/cualquiera")
    if usuario is not None:
        force_authenticate(peticion, user=usuario)
    return Vista.as_view()(peticion).status_code


@pytest.fixture
def usuarios() -> dict[Rol, Usuario]:
    celulares = {
        Rol.CLIENTE: "+51900000001",
        Rol.TECNICO: "+51900000002",
        Rol.ADMIN_B2B: "+51900000003",
        Rol.OPS: "+51900000004",
    }
    return {
        rol: Usuario.objects.create_user(celular, rol=rol) for rol, celular in celulares.items()
    }


@pytest.mark.parametrize(
    ("permiso", "rol_que_pasa"),
    [(EsCliente, Rol.CLIENTE), (EsTecnico, Rol.TECNICO), (EsOps, Rol.OPS)],
)
def test_cada_permiso_deja_pasar_solo_a_su_rol(usuarios, permiso, rol_que_pasa):
    for rol, usuario in usuarios.items():
        esperado = 200 if rol == rol_que_pasa else 403
        assert responder_con(permiso, usuario) == esperado, rol


def test_un_permiso_para_varios_roles(usuarios):
    quien_pide = solo_roles(Rol.CLIENTE, Rol.ADMIN_B2B)
    assert responder_con(quien_pide, usuarios[Rol.CLIENTE]) == 200
    assert responder_con(quien_pide, usuarios[Rol.ADMIN_B2B]) == 200
    assert responder_con(quien_pide, usuarios[Rol.TECNICO]) == 403
    assert quien_pide.__name__ == "SoloClienteAdminB2B"


def test_sin_sesion_no_pasa_nadie():
    assert responder_con(EsCliente) == 401
