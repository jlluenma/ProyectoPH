#!/bin/sh

# Ejecutar collectstatic (Esto crea los archivos CSS)
echo "Running collectstatic..."
python manage.py collectstatic --no-input

# Aplicar migraciones
echo "Applying migrations..."
python manage.py migrate --no-input

# El script termina aquí. Railway ejecutará el CMD (Gunicorn) automáticamente después.

# 3. NOTA: El proceso se detiene aquí. Railway usará este script
# y luego, automáticamente, ejecutará:
# exec gunicorn ProyectoPH.wsgi:application --bind 0.0.0.0:$PORT
# justo al final.

# Por lo tanto, no necesitamos la última línea de Gunicorn aquí.
# El script termina aquí después de las migraciones.


#!/bin/sh

# Si PORT no está definido, usa 8000 por defecto
#PORT=${PORT:-8000}

#echo 'Running collectstatic...'
# Usamos el settings por defecto definido en manage.py o variables de entorno
#python manage.py collectstatic --no-input

#echo 'Applying migrations...'
# Opcional: Si no tienes el comando wait_for_db, elimina la siguiente línea
# python manage.py wait_for_db 
#python manage.py migrate

#echo 'Running server...'
# Lanzamos Gunicorn apuntando a TU proyecto
#gunicorn ProyectoPH.wsgi:application --bind 0.0.0.0:$PORT