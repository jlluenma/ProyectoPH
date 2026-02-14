from django.db import migrations


def limpiar_ruta_archivo(apps, schema_editor):
    Auditoria = apps.get_model('appPH', 'Auditoria')
    Auditoria.objects.exclude(rutaArchivo__isnull=True).exclude(rutaArchivo='').update(rutaArchivo=None)


class Migration(migrations.Migration):

    dependencies = [
        ('appPH', '0035_usuario_ultimo_acceso'),
    ]

    operations = [
        migrations.RunPython(limpiar_ruta_archivo, migrations.RunPython.noop),
    ]
