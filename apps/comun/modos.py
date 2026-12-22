"""Cómo se factura un servicio. Python puro, para que cualquier dominio pueda usarlo."""

from enum import StrEnum


class Modo(StrEnum):
    B2C = "b2c"  # cliente final: boleta del técnico y boleta de CHAMBA por su tarifa
    PSI = "psi"  # empresa: el técnico emite boleta a PSI y PSI factura a la administradora


ETIQUETAS_DE_MODO = {Modo.B2C: "Cliente final", Modo.PSI: "Empresa (PSI)"}
