#!/bin/sh
set -e

if [ "${MIGRATE_ON_START:-1}" = "1" ]; then
    echo "Applying migrations..."
    python manage.py migrate --no-input
fi

exec "$@"