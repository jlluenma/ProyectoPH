# Dockerfile

FROM python:3.11-slim

# 1. INSTALAR DEPENDENCIAS DE SISTEMA PARA WEASYPRINT (CRÍTICO)
# Esto instala Pango, Cairo, y librerías necesarias para Pillow
RUN apt-get update \
    && apt-get install -y \
    # Dependencias de Python/Postgres (libpq-dev para psycopg2)
    build-essential \
    python3-dev \
    libpq-dev \
    # Dependencias de Imagen (Pillow/JPEG)
    zlib1g-dev \
    libjpeg-dev \
    # Dependencias CRÍTICAS de WeasyPrint (Pango, Cairo)
    libffi-dev \
    libcairo2 \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libgdk-pixbuf2.0-0 \
    shared-mime-info \
    # Limpieza de caché (CRÍTICO)
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* # 2. Configurar directorio de trabajo
WORKDIR /app

# 3. Copiar requerimientos e instalarlos
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt

# 4. Copiar el resto del código
COPY . /app/

# 5. Recolectar estáticos (CSS/JS de Tailwind)
RUN python manage.py collectstatic --noinput

# 6. Comando para iniciar el servidor (Gunicorn)
# Reemplaza 'ProyectoPH' con el nombre de tu carpeta wsgi.py
CMD ["gunicorn", "ProyectoPH.wsgi:application", "--bind", "0.0.0.0:8000"]