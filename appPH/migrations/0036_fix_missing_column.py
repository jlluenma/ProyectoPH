# Generated manually to fix production schema desync

from django.db import migrations, connection

def check_and_add_column(apps, schema_editor):
    table_name = "appPH_usuario"
    column_name = "ultimo_acceso"
    
    with connection.cursor() as cursor:
        # Check if column exists
        # This introspection works for most DBs including Postgres and SQLite
        introspection = connection.introspection
        try:
            table_description = introspection.get_table_description(cursor, table_name)
            existing_columns = [col.name for col in table_description]
            
            if column_name in existing_columns:
                print(f"✅ Migration 0036: Column '{column_name}' already exists. Skipping.")
                return
        except Exception as e:
            print(f"⚠️ Migration 0036: Error inspecting table: {e}. Proceeding carefully.")

        # If we get here, column might be missing
        print(f"🔧 Migration 0036: Adding missing column '{column_name}'...")
        
        # Adding column via Schema Editor or Raw SQL
        # We use Raw SQL to be safe against state mismatch
        if connection.vendor == 'postgresql':
            cursor.execute(f'ALTER TABLE "{table_name}" ADD COLUMN "{column_name}" timestamp with time zone NULL;')
        elif connection.vendor == 'sqlite':
            cursor.execute(f'ALTER TABLE "{table_name}" ADD COLUMN "{column_name}" datetime NULL;')
        else:
             cursor.execute(f'ALTER TABLE "{table_name}" ADD COLUMN "{column_name}" timestamp NULL;')

class Migration(migrations.Migration):

    dependencies = [
        ('appPH', '0035_usuario_ultimo_acceso'),
    ]

    operations = [
        migrations.RunPython(check_and_add_column),
    ]
