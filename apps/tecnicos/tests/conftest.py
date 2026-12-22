"""Ayudas de las pruebas de técnicos. Las comunes a todas las apps están en /conftest.py."""

import pytest

JPG = b"\xff\xd8\xff\xe0" + b"contenido de una foto"
PNG = b"\x89PNG\r\n\x1a\n" + b"contenido de una imagen"
PDF = b"%PDF-1.7\n" + b"contenido de un certificado"

DATOS_DE_REGISTRO = {
    "nombre": "Jorge Quispe",
    "dni": "45871234",
    "distrito": "Lince",
    "oficios": ["gasfiteria", "electricidad"],
    "acepta_terminos": True,
}


def archivo(nombre: str = "foto.jpg", contenido: bytes = JPG):
    """Un archivo como el que sube la app."""
    from django.core.files.uploadedfile import SimpleUploadedFile

    return SimpleUploadedFile(nombre, contenido)


@pytest.fixture
def ops(sesion_de):
    """Cliente HTTP con sesión de Operaciones."""
    cliente, usuario = sesion_de("+51900000009", rol="ops", nombre="Olga de Operaciones")
    cliente.usuario = usuario
    return cliente


@pytest.fixture
def registrar_tecnico(sesion_de):
    """Registra un técnico por la API y devuelve su cliente HTTP y su perfil.

    El cliente HTTP queda con la sesión del técnico; el perfil es el modelo Tecnico.
    """
    from apps.tecnicos.models import Tecnico

    def _registrar(celular: str = "+51987654321", **cambios):
        cliente, usuario = sesion_de(celular)
        respuesta = cliente.post(
            "/api/v1/tecnicos/registro", {**DATOS_DE_REGISTRO, **cambios}, format="json"
        )
        assert respuesta.status_code == 201, respuesta.json()
        return cliente, Tecnico.objects.get(usuario=usuario)

    return _registrar


@pytest.fixture
def completar_requisitos():
    """Deja a un técnico con todo presentado: documentos, fotos, examen y mandato."""
    from apps.cuentas import services as cuentas
    from apps.tecnicos import services
    from apps.tecnicos.dominio import examen

    def _completar(tecnico):
        services.subir_documento(tecnico, tipo="dni", archivo=archivo("dni.jpg"))
        services.subir_documento(tecnico, tipo="selfie", archivo=archivo("selfie.png", PNG))
        services.subir_documento(tecnico, tipo="antecedentes", archivo=archivo("cul.pdf", PDF))
        for _ in range(3):
            services.agregar_foto(tecnico, archivo=archivo())
        services.rendir_examen(tecnico, respuestas=[p.correcta for p in examen.PREGUNTAS])
        cuentas.otorgar_consentimiento(tecnico.usuario, tipo="mandato_sunat")

    return _completar


@pytest.fixture
def tecnico_activo(registrar_tecnico, completar_requisitos, ops):
    """Un técnico ya aprobado por Operaciones. Devuelve su cliente HTTP y su perfil."""
    from apps.tecnicos import services
    from apps.tecnicos.models import TecnicoDocumento

    def _activo(celular: str = "+51987654321", **cambios):
        cliente, tecnico = registrar_tecnico(celular, **cambios)
        completar_requisitos(tecnico)
        for documento in TecnicoDocumento.objects.filter(tecnico=tecnico).exclude(tipo="examen"):
            services.revisar_documento(documento.id, aprobado=True, por=ops.usuario)
        services.aprobar(tecnico.id, por=ops.usuario)
        tecnico.refresh_from_db()
        return cliente, tecnico

    return _activo
