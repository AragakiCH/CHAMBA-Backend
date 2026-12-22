"""Consentimientos que el usuario otorga y puede revocar (Ley 29733 de datos personales)."""

from enum import StrEnum


class TipoDeConsentimiento(StrEnum):
    DATOS_PERSONALES = "datos_personales"
    MANDATO_SUNAT = "mandato_sunat"  # el técnico autoriza a emitir boletas a su nombre
    USO_DE_FOTOS = "uso_fotos"  # fotos del trabajo en el portafolio del técnico


ETIQUETAS_DE_CONSENTIMIENTO = {
    TipoDeConsentimiento.DATOS_PERSONALES: "Tratamiento de datos personales",
    TipoDeConsentimiento.MANDATO_SUNAT: "Mandato SUNAT",
    TipoDeConsentimiento.USO_DE_FOTOS: "Uso de fotos",
}
