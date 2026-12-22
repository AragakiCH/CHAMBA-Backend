"""Las cuentas creadas con `createsuperuser` son de Operaciones.

Una cuenta de administración creada en las primeras etapas pudo quedar con el rol por
defecto, `cliente`. Con ese rol entra al Admin pero la API de Operaciones la rechaza.
"""

from django.db import migrations


def corregir(apps, schema_editor):
    Usuario = apps.get_model("cuentas", "Usuario")
    Usuario.objects.filter(is_superuser=True, rol="cliente").update(rol="ops")


class Migration(migrations.Migration):
    dependencies = [("cuentas", "0003_normalizar_celulares")]

    operations = [migrations.RunPython(corregir, migrations.RunPython.noop)]
