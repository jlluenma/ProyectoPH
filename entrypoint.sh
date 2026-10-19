#!/bin/sh
set -e

# Railway migra al arrancar (MIGRATE_ON_START por defecto 1).
# En Cloud Run conviene migrar con un Job aparte y poner MIGRATE_ON_START=0.
if [ "${MIGRATE_ON_START:-1}" = "1" ]; then
    echo "Applying migrations..."
    python manage.py migrate --no-input
fi

exec "$@"
