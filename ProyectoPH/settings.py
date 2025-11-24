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
    'cloudinary_storage', # 🛑 Cloudinary Storage
    'cloudinary',         # 🛑 Cloudinary Base
    
    # Custom Apps
    'appPH.apps.AppphConfig', 
]

# ----------------------------------------------------------------------
# 3. MIDDLEWARE (WhiteNoise para servir estáticos)
# ----------------------------------------------------------------------

MIDDLEWARE = [
    # Seguridad y Sesión (Debe ir primero)
    'django.middleware.security.SecurityMiddleware',
    
    # 🛑 WhiteNoise debe ir aquí para servir archivos estáticos 🛑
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

# 🛑 NUEVO: Detectar si estamos en la fase de construcción de Docker 🛑
IN_DOCKER_BUILD = os.environ.get('IN_DOCKER_BUILD', 'False') == 'True'

# CRÍTICO: Si estamos construyendo o la URL existe, usa la configuración real
if not IN_DOCKER_BUILD:
    DATABASES = {
        'default': dj_database_url.config(
            # Si la variable existe en el entorno, la usa. Si no, usa el fallback de SQLite.
            default=config('DATABASE_URL', default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}"),
            conn_max_age=600
        )
    }
else:
    # 🛑 FALLBACK DURANTE EL BUILD: Usar SQLite simple y estático. 🛑
    # Esto resuelve el UndefinedValueError, ya que no se necesita dj_database_url.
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

# 🛑 LÓGICA CONDICIONAL PARA EL BUILD DE DOCKER 🛑
if not IN_DOCKER_BUILD:
    # CONFIGURACIÓN DE PRODUCCIÓN (Cloudinary)
    # Solo se activa cuando la app corre realmente (y tiene las env vars)
    
    CLOUDINARY_STORAGE = {
        'CLOUD_NAME': config('CLOUDINARY_CLOUD_NAME'),
        'API_KEY': config('CLOUDINARY_API_KEY'),
        'API_SECRET': config('CLOUDINARY_API_SECRET'),
    }

    # Usar Cloudinary para media
    DEFAULT_FILE_STORAGE = 'cloudinary_storage.storage.MediaCloudinaryStorage'
    
else:
    # CONFIGURACIÓN DE BUILD (Local / Docker)
    # Durante collectstatic, no necesitamos Cloudinary, usamos almacenamiento local dummy
    # para evitar el error de 'UndefinedValueError'.
    
    DEFAULT_FILE_STORAGE = 'django.core.files.storage.FileSystemStorage'
    
    # Definimos valores dummy para evitar errores si alguna app los busca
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

# Contraseña y validadores (Se mantienen estándar)
# ... (Bloque de AUTH_PASSWORD_VALIDATORS se mantiene) ...

LANGUAGE_CODE = 'es-pe'
TIME_ZONE = 'America/Lima'
USE_I18N = True
USE_TZ = True # Usamos zonas horarias (Timezone Aware)

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'