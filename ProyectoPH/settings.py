"""
Django settings for ProyectoPH project.
Configured for Railway/Cloudinary Deployment.
"""

from pathlib import Path
import os
import dj_database_url
from decouple import config

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# ----------------------------------------------------------------------
# 1. SEGURIDAD Y CONFIGURACIÓN DE ENTORNO
# ----------------------------------------------------------------------

# Carga segura desde el archivo .env (o variables de entorno de Railway)
SECRET_KEY = config('SECRET_KEY', default='super_clave_falsa_solo_para_el_build')
DEBUG = config('DEBUG', default=False, cast=bool)
ALLOWED_HOSTS = config('ALLOWED_HOSTS', default='127.0.0.1,localhost').split(',')

# Detectar si estamos en construcción (Opcional, pero útil para estáticos)
IN_DOCKER_BUILD = os.environ.get('IN_DOCKER_BUILD', 'False') == 'True'


# ----------------------------------------------------------------------
# 2. DEFINICIÓN DE APLICACIONES
# ----------------------------------------------------------------------

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    
    # Third-Party Apps
    'rest_framework',
    'cloudinary_storage',
    'cloudinary',
    
    # Custom Apps
    'appPH.apps.AppphConfig', 
]

# ----------------------------------------------------------------------
# 3. MIDDLEWARE
# ----------------------------------------------------------------------

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]


# ----------------------------------------------------------------------
# 4. RUTAS Y TEMPLATES
# ----------------------------------------------------------------------

ROOT_URLCONF = 'ProyectoPH.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'], 
        'APP_DIRS': True, 
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'ProyectoPH.wsgi.application'


# ----------------------------------------------------------------------
# 5. BASE DE DATOS (Lógica Blindada)
# ----------------------------------------------------------------------
# Si DATABASE_URL_RAW es None, vacío o no empieza con 'postgres', asumimos que NO es producción.
DATABASE_URL_RAW = config('DATABASE_URL', default=None)

# Verificamos si hay una URL válida de Postgres
if DATABASE_URL_RAW and DATABASE_URL_RAW.startswith('postgres'):
    # Configuración base
    db_config = dj_database_url.parse(DATABASE_URL_RAW, conn_max_age=600)
    
    # Solo forzamos SSL si NO estamos en entorno local (DEBUG=False)
    # Railway requiere SSL, pero tu Postgres local en Windows probablemente no.
    if not DEBUG:
        db_config['OPTIONS'] = {'sslmode': 'require'}
        
    DATABASES = {
        'default': db_config
    }
else:
    # CASO B: DESARROLLO LOCAL (SQLite)
    print("⚠️ Usando SQLite local (No se detectó DATABASE_URL de Postgres válida)")
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

# ----------------------------------------------------------------------
# 6. ARCHIVOS ESTÁTICOS Y MEDIA (Cloudinary)
# ----------------------------------------------------------------------

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')

# Lógica para Cloudinary (Similar a la BD)
# Solo usamos Cloudinary si no estamos construyendo y tenemos credenciales
if not IN_DOCKER_BUILD:
    CLOUDINARY_STORAGE = {
        'CLOUD_NAME': config('CLOUDINARY_CLOUD_NAME', default=''),
        'API_KEY': config('CLOUDINARY_API_KEY', default=''),
        'API_SECRET': config('CLOUDINARY_API_SECRET', default=''),
    }
    DEFAULT_FILE_STORAGE = 'cloudinary_storage.storage.MediaCloudinaryStorage'
else:
    # Fallback local para build
    DEFAULT_FILE_STORAGE = 'django.core.files.storage.FileSystemStorage'
    CLOUDINARY_STORAGE = {
        'CLOUD_NAME': 'dummy',
        'API_KEY': 'dummy',
        'API_SECRET': 'dummy',
    }


# ----------------------------------------------------------------------
# 7. AUTENTICACIÓN Y LOCALIZACIÓN
# ----------------------------------------------------------------------

LOGIN_URL = 'signin'
LOGIN_REDIRECT_URL = 'home'
LOGOUT_REDIRECT_URL = 'signin'

LANGUAGE_CODE = 'es-pe'
TIME_ZONE = 'America/Lima'
USE_I18N = True
USE_TZ = True 

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'