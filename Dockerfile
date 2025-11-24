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

# 4. COPIAR CÓDIGO DEL PROYECTO
COPY . /app/ 

# 5. CONFIGURACIÓN DEL BUILD
ENV IN_DOCKER_BUILD True 

# 6. EJECUTAR COMANDOS DE DJANGO
RUN python manage.py collectstatic --noinput

# LIMPIEZA
ENV IN_DOCKER_BUILD False

# NUEVOS PASOS PARA EL ENTRYPOINT SCRIPT

# 7. Copiar el script de entrada y darle permisos de ejecución
COPY entrypoint.sh /app/entrypoint.sh
RUN chmod +x /app/entrypoint.sh

# 8. Definir el script como el punto de entrada
# Esto es lo que se ejecuta al inicio del contenedor.
ENTRYPOINT ["/bin/sh", "/app/entrypoint.sh"]

