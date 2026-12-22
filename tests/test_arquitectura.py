"""La regla entre apps: una app solo usa de otra sus `services` y `selectors`.

`lint-imports` vigila las capas dentro de cada app. Esta prueba vigila lo que pasa entre
apps: lee los imports de todo el código (sin ejecutarlo) y falla si una app importa los
modelos, el dominio o la API de otra. `comun` es la excepción: es de todas.
"""

import ast
from pathlib import Path

APPS = Path(__file__).resolve().parent.parent / "apps"
PERMITIDOS = {"services", "selectors"}


def _modulos_importados(archivo: Path) -> set[str]:
    modulos = set()
    for nodo in ast.walk(ast.parse(archivo.read_text(encoding="utf-8"))):
        if isinstance(nodo, ast.Import):
            modulos.update(alias.name for alias in nodo.names)
        elif isinstance(nodo, ast.ImportFrom) and nodo.module and nodo.level == 0:
            modulos.add(nodo.module)
            modulos.update(f"{nodo.module}.{alias.name}" for alias in nodo.names)
    return modulos


def test_una_app_solo_usa_de_otra_sus_servicios_y_selectores():
    faltas = []
    for archivo in sorted(APPS.rglob("*.py")):
        app, *resto = archivo.relative_to(APPS).parts
        if {"tests", "migrations"} & set(resto):
            continue  # las pruebas sí pueden mirar las tablas de otra app para comprobar
        for modulo in sorted(_modulos_importados(archivo)):
            partes = modulo.split(".")
            if len(partes) < 3 or partes[0] != "apps":
                continue
            otra, capa = partes[1], partes[2]
            if otra not in (app, "comun") and capa not in PERMITIDOS:
                faltas.append(f"{archivo.relative_to(APPS.parent)} importa {modulo}")
    assert not faltas, "Imports entre apps fuera de services/selectors:\n" + "\n".join(faltas)
