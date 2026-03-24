# Dockerfile

# Usamos una imagen base estable
FROM python:3.11-slim

# Establecer variables de entorno
ENV PYTHONUNBUFFERED 1
ENV PYTHONDONTWRITEBYTECODE 1

# 1. INSTALAR DEPENDENCIAS DE SISTEMA
# Incluye Pango, Cairo, y las dependencias de compilación para WeasyPrint
RUN apt-get update \
    && apt-get install -y \
    build-essential python3-dev libpq-dev libffi-dev \
    libxml2-dev libxslt1-dev \
    zlib1g-dev libjpeg-dev \
    libcairo2 libpango-1.0-0 libpangocairo-1.0-0 \
    libgdk-pixbuf-2.0-0 shared-mime-info \
    tesseract-ocr tesseract-ocr-spa \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# 2. Configurar directorio de trabajo
WORKDIR /app

# 3. Copiar y instalar REQUERIMIENTOS DE PYTHON
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt

# 4. COPIAR CÓDIGO DEL PROYECTO
COPY . /app/ 

# 5. CONFIGURACIÓN DEL BUILD (Para que settings.py use SQLite)
# Esto es CRÍTICO para que collectstatic se ejecute sin depender de DATABASE_URL
ENV IN_DOCKER_BUILD True 

# 6. EJECUTAR COMANDOS DE DJANGO (Preparación)
RUN python manage.py collectstatic --noinput

# LIMPIEZA
ENV IN_DOCKER_BUILD False

# 7. CONFIGURAR SCRIPT DE ENTRADA
# Copiar el script de inicialización de la DB y darle permisos
COPY entrypoint.sh /app/entrypoint.sh
RUN chmod +x /app/entrypoint.sh

# 🛑 8. PUNTO DE ENTRADA (Inicia el script)
# Esto ejecuta las migraciones antes de arrancar el servidor
ENTRYPOINT ["/app/entrypoint.sh"]

# 🛑 9. COMANDO PRINCIPAL (El servidor final)
# Usamos el formato Shell para que Docker interprete la variable $PORT
CMD gunicorn ProyectoPH.wsgi:application --bind 0.0.0.0:$PORT