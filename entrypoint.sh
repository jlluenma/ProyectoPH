#!/bin/sh

# Si PORT no está definido, usa 8000 por defecto
PORT=${PORT:-8000}

echo 'Running collecstatic...'
python manage.py collectstatic --no-input

echo 'Applying migrations...'
# Nota: La línea wait_for_db no es necesaria si ya haces migrate aquí, 
# pero si la usas, asegúrate de que el comando exista.
python manage.py migrate

echo 'Running server...'
exec gunicorn ProyectoPH.wsgi:application --bind 0.0.0.0:$PORT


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