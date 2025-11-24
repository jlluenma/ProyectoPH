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
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt

# 🛑 PASO CRÍTICO: COPIAR EL CÓDIGO DEL PROYECTO (settings.py, manage.py, ProyectoPH) 🛑
# Esto DEBE ocurrir antes de ejecutar cualquier comando manage.py
COPY . /app/

# 5. Ejecutar comandos de Django (Ahora las librerías existen)
# Recolectar archivos estáticos (CSS Tailwind)
# El problema de 'ModuleNotFoundError' al correr manage.py se resuelve con el COPY correcto.
RUN python manage.py collectstatic --noinput

# 6. Comando para iniciar el servidor (Gunicorn)
CMD ["gunicorn", "ProyectoPH.wsgi:application", "--bind", "0.0.0.0:8000"]