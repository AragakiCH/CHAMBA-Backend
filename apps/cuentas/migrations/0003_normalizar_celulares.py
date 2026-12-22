"""Pasa los celulares ya guardados al formato único +51987654321.

Desde la etapa 2 el celular se guarda siempre así. Las cuentas creadas antes (por
ejemplo, con createsuperuser) pueden tener solo los nueve dígitos.
"""

from django.db import migrations


def _normalizar(celular: str) -> str | None:
    """Copia de apps.cuentas.dominio.celular.normalizar, congelada para esta migración."""
    digitos = "".join(c for c in celular if c.isdigit())
    if digitos.startswith("00"):
        digitos = digitos[2:]
    if len(digitos) == 11 and digitos.startswith("51"):
        digitos = digitos[2:]
    if len(digitos) != 9 or digitos[0] != "9":
        return None
    return f"+51{digitos}"


def normalizar_celulares(apps, schema_editor):
    Usuario = apps.get_model("cuentas", "Usuario")
    for usuario in Usuario.objects.all():
        normalizado = _normalizar(usuario.celular)
        if normalizado is None or normalizado == usuario.celular:
            continue
        if Usuario.objects.filter(celular=normalizado).exists():
            continue  # ya hay otra cuenta con ese número: se deja para revisión manual
        usuario.celular = normalizado
        usuario.save(update_fields=["celular"])


class Migration(migrations.Migration):
    dependencies = [
        ("cuentas", "0002_direcciones_consentimientos_dispositivos_codigos_otp"),
    ]

    operations = [
        migrations.RunPython(normalizar_celulares, migrations.RunPython.noop),
    ]
