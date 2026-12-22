"""Dónde se guardan los archivos subidos. Hay dos almacenes (ver STORAGES en settings).

- público: fotos del portafolio. Cada foto tiene una dirección que cualquiera puede abrir.
- privado: DNI, selfie y antecedentes. No tienen dirección: solo se descargan por un
  endpoint que comprueba quién pide el archivo.

En desarrollo ambos son carpetas dentro de media/. En producción serán un almacenamiento
tipo S3, con cifrado para el privado.
"""

from django.core.files.storage import FileSystemStorage, Storage, storages


class CarpetaPrivada(FileSystemStorage):
    """Carpeta local para archivos privados: guarda igual, pero no les da dirección."""

    def url(self, name):
        raise ValueError("Un archivo privado no tiene dirección pública.")


def almacen_publico() -> Storage:
    return storages["default"]


def almacen_privado() -> Storage:
    return storages["privado"]
