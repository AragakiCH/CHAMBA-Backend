"""Carga los seis oficios del simulador, cada uno con su asistente."""

from django.db import migrations

CATEGORIAS = [
    ("gasfiteria", "Gasfitería", "Juan"),
    ("electricidad", "Electricidad", "Juan"),
    ("cerrajeria", "Cerrajería", "Don Carlos"),
    ("limpieza", "Limpieza", "Rosita"),
    ("pintura", "Pintura", "Don Carlos"),
    ("aire", "Aire acond.", "Juan"),
]


def cargar(apps, schema_editor):
    Categoria = apps.get_model("solicitudes", "Categoria")
    for slug, nombre, asistente in CATEGORIAS:
        Categoria.objects.get_or_create(
            slug=slug, defaults={"nombre": nombre, "asistente": asistente}
        )


def quitar(apps, schema_editor):
    slugs = [slug for slug, _, _ in CATEGORIAS]
    apps.get_model("solicitudes", "Categoria").objects.filter(slug__in=slugs).delete()


class Migration(migrations.Migration):
    dependencies = [("solicitudes", "0001_initial")]

    operations = [migrations.RunPython(cargar, quitar)]
