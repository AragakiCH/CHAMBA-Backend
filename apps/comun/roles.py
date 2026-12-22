"""Los cuatro roles de usuario. Python puro, para que el dominio pueda usarlos."""

from enum import StrEnum


class Rol(StrEnum):
    CLIENTE = "cliente"
    TECNICO = "tecnico"
    ADMIN_B2B = "admin_b2b"
    OPS = "ops"


ETIQUETAS_DE_ROL = {
    Rol.CLIENTE: "Cliente",
    Rol.TECNICO: "Técnico",
    Rol.ADMIN_B2B: "Administrador B2B",
    Rol.OPS: "Operaciones",
}
