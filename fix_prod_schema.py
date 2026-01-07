import os
import django
from django.db import connection, utils

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'ProyectoPH.settings')
django.setup()

def fix_schema():
    print("--- Verificando esquema de Base de Datos (Producción) ---")
    
    table_name = "appPH_usuario"
    column_name = "ultimo_acceso"
    
    with connection.cursor() as cursor:
        # 1. Check if column exists strictly
        try:
            print(f"Verificando columna '{column_name}' en tabla '{table_name}'...")
            cursor.execute(f"SELECT {column_name} FROM {table_name} LIMIT 1")
            print("✅ La columna ya existe. No se requiere acción.")
            return
            
        except utils.ProgrammingError:
            # Postgres lanza error si la columna no existe.
            # Debemos hacer rollback de esta "transacción" de prueba si estamos en un bloque atómico,
            # pero aquí estamos en autocommit mode por defecto en scripts.
            print("⚠️ La columna FALTABA. Detectado ProgrammingError (esperado).")
            # Necesario para limpiar el estado de la conexión en algunos entornos
            connection.rollback() 
        except Exception as e:
            print(f"⚠️ Error verificando columna: {e}")
            connection.rollback()

        # 2. Add column manually
        print("🔧 Intentando agregar columna manualmente...")
        try:
            # Determinar motor para sintaxis (aunque Railway es Postgres)
            engine = connection.vendor
            print(f"Motor de BD detectado: {engine}")
            
            sql = ""
            if engine == 'postgresql':
                sql = f'ALTER TABLE "{table_name}" ADD COLUMN "{column_name}" timestamp with time zone NULL;'
            elif engine == 'sqlite':
                sql = f'ALTER TABLE "{table_name}" ADD COLUMN "{column_name}" datetime NULL;'
            else:
                # Fallback standard SQL
                sql = f'ALTER TABLE "{table_name}" ADD COLUMN "{column_name}" timestamp NULL;'
            
            cursor.execute(sql)
            print(f"✅ ÉXITO: Columna '{column_name}' agregada manualmente.")
            
        except Exception as e:
            print(f"❌ FALLÓ la corrección manual: {e}")

if __name__ == '__main__':
    fix_schema()
