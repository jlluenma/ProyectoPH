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
# 1. SEGURIDAD Y CONFIGURACIÓN DE ENTORNO (CRÍTICO)
# ----------------------------------------------------------------------

# Carga segura desde el archivo .env (o variables de entorno de Railway)
SECRET_KEY = config('SECRET_KEY', default='super_clave_falsa_solo_para_el_build')
DEBUG = config('DEBUG', default=False, cast=bool)
ALLOWED_HOSTS = config('ALLOWED_HOSTS', default='127.0.0.1,localhost').split(',')

# 🛑 VARIABLES DE ESTADO Y ENTORNO (DEBEN ESTAR AQUÍ) 🛑
IN_DOCKER_BUILD = os.environ.get('IN_DOCKER_BUILD', 'False') == 'True' 
DATABASE_URL_ENV = config('DATABASE_URL', default='')


# ----------------------------------------------------------------------
# 2. DEFINICIÓN DE APLICACIONES
# ----------------------------------------------------------------------

INSTALLED_APPS = [
    # Django Core Apps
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
# 5. BASE DE DATOS (Configuración para Producción/Railway)
# ----------------------------------------------------------------------

if not IN_DOCKER_BUILD:
    # 🛑 CONFIGURACIÓN DE EJECUCIÓN (PRODUCCIÓN/DESARROLLO) 🛑
    if DATABASE_URL_ENV:
        # Opción 1: Conexión PostgreSQL (Producción - si la variable existe)
        DATABASES = {
            'default': dj_database_url.config(
                default=DATABASE_URL_ENV,
                conn_max_age=600
            )
        }
    else:
        # Opción 2: Fallback SQLite (Desarrollo local - si la variable está vacía)
        DATABASES = {
            'default': {
                'ENGINE': 'django.db.backends.sqlite3',
                'NAME': BASE_DIR / 'db.sqlite3',
            }
        }
else:
    # FALLBACK DURANTE EL BUILD (SQLite estático)
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }


# ----------------------------------------------------------------------
# 6. ARCHIVOS ESTÁTICOS Y MEDIA (Cloudinary)
# ----------------------------------------------------------------------

# STATIC FILES (Tailwind CSS, JS)
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

# MEDIA FILES (Evidencias, PDFs)
MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')


# LÓGICA CONDICIONAL PARA EL BUILD DE DOCKER
if not IN_DOCKER_BUILD:
    # CONFIGURACIÓN DE PRODUCCIÓN (Cloudinary)
    CLOUDINARY_STORAGE = {
        'CLOUD_NAME': config('CLOUDINARY_CLOUD_NAME'),
        'API_KEY': config('CLOUDINARY_API_KEY'),
        'API_SECRET': config('CLOUDINARY_API_SECRET'),
    }
    DEFAULT_FILE_STORAGE = 'cloudinary_storage.storage.MediaCloudinaryStorage'
    
else:
    # CONFIGURACIÓN DE BUILD (Local / Docker)
    DEFAULT_FILE_STORAGE = 'django.core.files.storage.FileSystemStorage'
    
    CLOUDINARY_STORAGE = {
        'CLOUD_NAME': 'build_dummy',
        'API_KEY': 'build_dummy',
        'API_SECRET': 'build_dummy',
    }


# ----------------------------------------------------------------------
# 7. AUTENTICACIÓN Y LOCALIZACIÓN
# ----------------------------------------------------------------------

LOGIN_URL = 'signin'
LOGIN_REDIRECT_URL = 'home'
LOGOUT_REDIRECT_URL = 'signin'

LANGUAGE_CODE = 'es-pe'
TIME_ZONE = 'America/Lima' # Usando Lima como zona horaria base de Perú (UTC-5)
USE_I18N = True
USE_TZ = True 

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'