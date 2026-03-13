#!/bin/sh

echo "Running collectstatic..."
python manage.py collectstatic --no-input

echo "Applying migrations..."
python manage.py migrate --no-input

echo "Starting server..."
exec "$@"
