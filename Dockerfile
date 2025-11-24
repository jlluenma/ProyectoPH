# Dockerfile

FROM python:3.11-slim

# 1. INSTALAR DEPENDENCIAS DE SISTEMA PARA WEASYPRINT (CRÍTICO)
# Esto instala Pango, Cairo, y librerías necesarias para Pillow
RUN apt-get update && apt-get install -y \
    build-essential \
    python3-dev \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libgdk-pixbuf2.0-0 \
    shared-mime-info \
    libffi-dev \
    libcairo2 \
    # Librerías necesarias para Pillow/otras
    zlib1g-dev \
    libjpeg-dev \
    && apt-get clean

# 2. Configurar directorio de trabajo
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