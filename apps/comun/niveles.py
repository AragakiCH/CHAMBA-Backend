"""Los tres niveles de un técnico. Python puro, para que el dominio pueda usarlos."""

from enum import StrEnum


class Nivel(StrEnum):
    """A más nivel, menos comisión cobra CHAMBA."""

    BASE = "base"
    PRO = "pro"
    ELITE = "elite"


ETIQUETAS_DE_NIVEL = {Nivel.BASE: "Base", Nivel.PRO: "Pro", Nivel.ELITE: "Elite"}
