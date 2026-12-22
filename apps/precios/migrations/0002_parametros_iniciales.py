"""Carga la versión 1 de los parámetros: los valores del simulador (core.js)."""

from datetime import UTC, datetime

from django.db import migrations

# Las tasas son decimales y los montos van en céntimos. Esta lista es una foto fija:
# los cambios posteriores no se hacen aquí, sino creando una versión nueva desde la API.
VALORES = [
    ("igv", "0.18"),
    ("markup_base", "0.2"),
    ("markup_pro", "0.15"),
    ("markup_elite", "0.1"),
    ("renta_psi", "0.1"),
    ("deducible_nrus", "0"),
    ("detraccion_tasa", "0.12"),
    ("detraccion_desde", "70000"),
    ("tope_boleta", "70000"),
    ("fraccionar_boletas", "si"),
    ("aporte_consumo", "0.01"),
    ("nrus_tramo_1_hasta", "500000"),
    ("nrus_tramo_1_cuota", "2000"),
    ("nrus_tramo_2_hasta", "800000"),
    ("nrus_tramo_2_cuota", "5000"),
]
VIGENTE_DESDE = datetime(2026, 1, 1, tzinfo=UTC)


def cargar(apps, schema_editor):
    Parametro = apps.get_model("precios", "Parametro")
    if Parametro.objects.exists():
        return
    Parametro.objects.bulk_create(
        Parametro(clave=clave, valor=valor, version=1, vigente_desde=VIGENTE_DESDE)
        for clave, valor in VALORES
    )


def quitar(apps, schema_editor):
    apps.get_model("precios", "Parametro").objects.filter(version=1).delete()


class Migration(migrations.Migration):
    dependencies = [("precios", "0001_initial")]

    operations = [migrations.RunPython(cargar, quitar)]
