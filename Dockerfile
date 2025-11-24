# Dockerfile

# Usamos una imagen base estable
FROM python:3.11-slim

# Establecer variables de entorno
ENV PYTHONUNBUFFERED 1
ENV PYTHONDONTWRITEBYTECODE 1

# 1. INSTALAR DEPENDENCIAS DE SISTEMA (Pango, Cairo, lxml, Postgres)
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
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt

# 🛑 4. COPIAR CÓDIGO DEL PROYECTO 🛑
# CRÍTICO: El código (settings.py, manage.py) debe estar disponible ANTES de cualquier manage.py
COPY . /app/ 

# 5. CONFIGURACIÓN DEL BUILD
# Inyectar una variable de entorno para que settings.py sepa que está en fase de construcción.
# Esto permite que Django use la configuración de la BD SQLite de fallback.
ENV IN_DOCKER_BUILD True 

# 6. EJECUTAR COMANDOS DE DJANGO
# Recolectar archivos estáticos (CSS Tailwind)
RUN python manage.py collectstatic --noinput

# LIMPIEZA (Opcional pero recomendado): Remover la variable de entorno de la imagen final 
# para que no interfiera con el tiempo de ejecución.
ENV IN_DOCKER_BUILD False

# 7. Comando para iniciar el servidor (Gunicorn)
# Dockerfile (Última línea)

# Usamos 'sh -c' explícitamente para que expanda la variable $PORT
CMD ["/bin/sh", "-c", "gunicorn ProyectoPH.wsgi:application --bind 0.0.0.0:${PORT:-8000}"]