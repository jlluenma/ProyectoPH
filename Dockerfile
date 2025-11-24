# Dockerfile

# Usamos una imagen base estable
FROM python:3.11-slim

# Establecer variables de entorno para que Python y Pip usen el modo unbuffered
ENV PYTHONUNBUFFERED 1
ENV PYTHONDONTWRITEBYTECODE 1

# 1. INSTALAR DEPENDENCIAS DE SISTEMA (WEASYPRINT Y COMPILACIÓN)
# Esto asegura que Pango, Cairo y los headers de lxml estén disponibles.
# Dockerfile (Bloque de RUN corregido)

# Usamos una imagen base estable
FROM python:3.11-slim

# Establecer variables de entorno
ENV PYTHONUNBUFFERED 1
ENV PYTHONDONTWRITEBYTECODE 1

# 1. INSTALAR DEPENDENCIAS DE SISTEMA (WEASYPRINT, PILLOW, POSTGRES)
RUN apt-get update \
    && apt-get install -y \
    # Dependencias de Python/Compilación
    build-essential \
    python3-dev \
    # Dependencias de la BD (psycopg2) y Headers
    libpq-dev \
    libffi-dev \
    # Dependencias de lxml (XML/HTML Parsing)
    libxml2-dev \
    libxslt1-dev \
    # Dependencias de Imagen (Pillow/JPEG)
    zlib1g-dev \
    libjpeg-dev \
    # Dependencias GRÁFICAS CRÍTICAS (Pango, Cairo)
    libcairo2 \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    shared-mime-info \
    # CORRECCIÓN: Usar el nombre de paquete estándar y vigente
    libgdk-pixbuf-2.0-0 \
    # Limpieza
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app

# 3. Copiar requerimientos e instalarlos
COPY requirements.txt /app/
# Usamos --no-cache-dir para ahorrar espacio
RUN pip install --no-cache-dir -r requirements.txt

# 4. Copiar el resto del código
COPY . /app/

# 5. Recolectar archivos estáticos (CSS Tailwind)
RUN python manage.py collectstatic --noinput

# 6. Comando para iniciar el servidor (Gunicorn)
# Reemplaza 'ProyectoPH' con el nombre real de tu carpeta wsgi.py
CMD ["gunicorn", "ProyectoPH.wsgi:application", "--bind", "0.0.0.0:8000"]