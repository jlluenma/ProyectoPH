# Dockerfile

# Usamos una imagen base estable
FROM python:3.11-slim

# Establecer variables de entorno
ENV PYTHONUNBUFFERED 1
ENV PYTHONDONTWRITEBYTECODE 1

# 1. INSTALAR DEPENDENCIAS DE SISTEMA (Pango, Cairo, etc.)
RUN apt-get update \
    && apt-get install -y \
    build-essential python3-dev libpq-dev libffi-dev \
    libxml2-dev libxslt1-dev \
    zlib1g-dev libjpeg-dev \
    libcairo2 libpango-1.0-0 libpangocairo-1.0-0 \
    libgdk-pixbuf-2.0-0 shared-mime-info \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# 2. Configurar directorio de trabajo
WORKDIR /app

# 3. Copiar y instalar REQUERIMIENTOS DE PYTHON
# CRÍTICO: Este paso debe instalar dj-database-url, WeasyPrint, etc.
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt

# 🛑 CORRECCIÓN: COPIAR EL CÓDIGO *DESPUÉS* DE LA INSTALACIÓN 🛑
# Esto hace que manage.py y settings.py (que tienen los imports) solo se carguen aquí.
COPY . /app/ 

# 5. Ejecutar comandos de Django (Ahora las librerías existen)
# Recolectar archivos estáticos (CSS Tailwind)
RUN python manage.py collectstatic --noinput

# 6. Comando para iniciar el servidor (Gunicorn)
CMD ["gunicorn", "ProyectoPH.wsgi:application", "--bind", "0.0.0.0:8000"]