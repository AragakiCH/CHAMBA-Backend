"""Qué documentos presenta un técnico y qué le falta para ser aprobado.

El alta tiene cinco fases, como en el simulador: datos, identidad, oficio, examen y SUNAT.
"""

from collections.abc import Mapping
from enum import StrEnum

from apps.comun.archivos import IMAGENES, JPG, PDF, PNG

from .errores import TipoDeDocumentoInvalido


class TipoDeDocumento(StrEnum):
    DNI = "dni"  # por ambos lados
    SELFIE = "selfie"  # con prueba de vida
    ANTECEDENTES = "antecedentes"  # Certificado Único Laboral (CUL)
    EXAMEN = "examen"  # no lleva archivo: registra que aprobó el examen


class EstadoDeDocumento(StrEnum):
    PENDIENTE = "pendiente"  # subido, espera revisión de Operaciones
    APROBADO = "aprobado"
    RECHAZADO = "rechazado"  # el técnico debe subirlo de nuevo


# Los que el técnico sube como archivo, y en qué formatos.
FORMATOS_POR_DOCUMENTO: Mapping[TipoDeDocumento, tuple[str, ...]] = {
    TipoDeDocumento.DNI: (JPG, PNG, PDF),
    TipoDeDocumento.SELFIE: IMAGENES,
    TipoDeDocumento.ANTECEDENTES: (PDF, JPG, PNG),
}
FORMATOS_DE_FOTO = IMAGENES

MIN_FOTOS_DE_EVIDENCIA = 3  # fotos de herramientas o de trabajos terminados


def formatos_de(tipo: str) -> tuple[str, ...]:
    """Formatos admitidos para ese documento. El examen no se sube."""
    try:
        return FORMATOS_POR_DOCUMENTO[TipoDeDocumento(tipo)]
    except (ValueError, KeyError):
        raise TipoDeDocumentoInvalido(
            "Ese documento no se sube. Los que se suben son: dni, selfie y antecedentes."
        ) from None


def requisitos_pendientes(
    *,
    documentos: Mapping[str, str],
    oficios: int,
    fotos: int,
    mandato_sunat: bool,
    para_aprobar: bool = False,
) -> list[str]:
    """Lista de lo que falta, como códigos estables que la app traduce a textos.

    `documentos` es {tipo: estado} de lo que el técnico ya presentó.

    Con `para_aprobar=False` responde al técnico: qué le falta a él por hacer.
    Con `para_aprobar=True` responde a Operaciones: además exige que cada documento
    esté revisado y aprobado.
    """
    faltan = []
    for tipo in FORMATOS_POR_DOCUMENTO:
        estado = documentos.get(tipo)
        if estado is None or estado == EstadoDeDocumento.RECHAZADO:
            faltan.append(f"subir_{tipo}")
        elif para_aprobar and estado != EstadoDeDocumento.APROBADO:
            faltan.append(f"revisar_{tipo}")
    if oficios < 1:
        faltan.append("elegir_oficios")
    if fotos < MIN_FOTOS_DE_EVIDENCIA:
        faltan.append("subir_fotos_de_evidencia")
    if documentos.get(TipoDeDocumento.EXAMEN) != EstadoDeDocumento.APROBADO:
        faltan.append("aprobar_examen")
    if not mandato_sunat:
        faltan.append("firmar_mandato_sunat")
    return faltan
