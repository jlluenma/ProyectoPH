# Imagen de producción (Railway hoy, Cloud Run después).
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8080

# Dependencias de sistema: WeasyPrint (Pango, Cairo) y Tesseract OCR en español
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
    build-essential python3-dev libpq-dev libffi-dev \
    libxml2-dev libxslt1-dev \
    zlib1g-dev libjpeg-dev \
    libcairo2 libpango-1.0-0 libpangocairo-1.0-0 \
    libgdk-pixbuf-2.0-0 shared-mime-info \
    tesseract-ocr tesseract-ocr-spa \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# collectstatic en el build: IN_DOCKER_BUILD permite arrancar settings sin SECRET_KEY ni BD.
RUN IN_DOCKER_BUILD=True python manage.py collectstatic --noinput

RUN chmod +x entrypoint.sh \
    && useradd --create-home app && chown -R app /app
USER app

EXPOSE 8080
ENTRYPOINT ["./entrypoint.sh"]
CMD ["sh", "-c", "exec gunicorn ProyectoPH.wsgi:application --bind 0.0.0.0:${PORT} --workers ${GUNICORN_WORKERS:-2} --timeout 120"]
