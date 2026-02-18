# Data migration: split item 7 and add items 8-17

from django.db import migrations


def actualizar_checklist_items(apps, schema_editor):
    ChecklistItem = apps.get_model('appPH', 'ChecklistItem')

    # 1. Actualizar item 7: quitar "y cartilla de extintores", solo cisterna
    try:
        item7 = ChecklistItem.objects.get(orden=7)
        item7.descripcion = 'Certificado de desinfeccion de cisterna'
        item7.save()
    except ChecklistItem.DoesNotExist:
        # Si no existe, crearlo
        ChecklistItem.objects.create(
            descripcion='Certificado de desinfeccion de cisterna',
            requiereEvidencia=True,
            requiereFecha=True,
            diasValidezFecha=180,
            tipo='fecha',
            orden=7,
            estado=True,
        )

    # 2. Crear nuevos items 8-17
    nuevos_items = [
        {
            'descripcion': 'Cartilla de extintores y protocolos de pruebas de extintores vigente',
            'requiereEvidencia': True,
            'requiereFecha': False,
            'diasValidezFecha': None,
            'tipo': 'normal',
            'orden': 8,
            'estado': True,
        },
        {
            'descripcion': 'Certificado de medicion - Resistencia de pozo a tierra',
            'requiereEvidencia': True,
            'requiereFecha': False,
            'diasValidezFecha': None,
            'tipo': 'normal',
            'orden': 9,
            'estado': True,
        },
        {
            'descripcion': 'Certificado de limpieza de trampa de grasa',
            'requiereEvidencia': True,
            'requiereFecha': False,
            'diasValidezFecha': None,
            'tipo': 'normal',
            'orden': 10,
            'estado': True,
        },
        {
            'descripcion': 'Checklist o cronograma de limpieza de campanas',
            'requiereEvidencia': True,
            'requiereFecha': False,
            'diasValidezFecha': None,
            'tipo': 'normal',
            'orden': 11,
            'estado': True,
        },
        {
            'descripcion': 'Plan de seguridad actualizado',
            'requiereEvidencia': True,
            'requiereFecha': False,
            'diasValidezFecha': None,
            'tipo': 'normal',
            'orden': 12,
            'estado': True,
        },
        {
            'descripcion': 'Certificado de capacitaciones en el manejo de extintores y primeros auxilios',
            'requiereEvidencia': True,
            'requiereFecha': False,
            'diasValidezFecha': None,
            'tipo': 'normal',
            'orden': 13,
            'estado': True,
        },
        {
            'descripcion': 'Plano de senalizacion',
            'requiereEvidencia': True,
            'requiereFecha': False,
            'diasValidezFecha': None,
            'tipo': 'normal',
            'orden': 14,
            'estado': True,
        },
        {
            'descripcion': 'Plano de evacuacion (SE/EV)',
            'requiereEvidencia': True,
            'requiereFecha': False,
            'diasValidezFecha': None,
            'tipo': 'normal',
            'orden': 15,
            'estado': True,
        },
        {
            'descripcion': 'Certificado de mantenimiento del sistema de aire acondicionado (firmado por un profesional)',
            'requiereEvidencia': True,
            'requiereFecha': False,
            'diasValidezFecha': None,
            'tipo': 'normal',
            'orden': 16,
            'estado': True,
        },
        {
            'descripcion': 'Cronograma de limpieza y desinfeccion de ductos y componentes del sistema de ventilacion (aire acondicionado)',
            'requiereEvidencia': True,
            'requiereFecha': False,
            'diasValidezFecha': None,
            'tipo': 'normal',
            'orden': 17,
            'estado': True,
        },
    ]

    for item_data in nuevos_items:
        ChecklistItem.objects.get_or_create(
            orden=item_data['orden'],
            defaults=item_data,
        )


def revertir(apps, schema_editor):
    ChecklistItem = apps.get_model('appPH', 'ChecklistItem')
    # Eliminar items 8-17
    ChecklistItem.objects.filter(orden__gte=8).delete()
    # Restaurar item 7 original
    try:
        item7 = ChecklistItem.objects.get(orden=7)
        item7.descripcion = 'Certificado desinfeccion de cisterna y cartilla de extintores'
        item7.save()
    except ChecklistItem.DoesNotExist:
        pass


class Migration(migrations.Migration):

    dependencies = [
        ('appPH', '0038_seed_checklist_items'),
    ]

    operations = [
        migrations.RunPython(actualizar_checklist_items, revertir),
    ]
