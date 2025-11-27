import os
from pathlib import Path
import dj_database_url
from decouple import config

#from environ import Env
#env = Env()
#Env.read_env()
#ENVIRONMENT = env('ENVIRONMENT', default='production')

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# ----------------------------------------------------------------------
# 1. SEGURIDAD Y CONFIGURACIÓN DE ENTORNO
# ----------------------------------------------------------------------

# Carga segura desde el archivo .env (o variables de entorno de Railway)
SECRET_KEY = config('SECRET_KEY', default='super_clave_falsa_solo_para_el_build')
DEBUG = config('DEBUG', default=False, cast=bool)
ALLOWED_HOSTS = config('ALLOWED_HOSTS', default='127.0.0.1,localhost').split(',')

CSRF_TRUSTED_ORIGINS = [
    'https://proyecto-ph-production.up.railway.app', 
]

# Detectar si estamos en construcción (Opcional, pero útil para estáticos)
# Usando 'True' en mayúsculas para ser consistente con el archivo original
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
    'cloudinary_storage', # Necesario para el almacenamiento
    'cloudinary',         # Necesario para las funciones de API de Cloudinary
    
    # Custom Apps
    'appPH.apps.AppphConfig', 
]

# ----------------------------------------------------------------------
# 3. MIDDLEWARE
# ----------------------------------------------------------------------

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    # WhiteNoise debe ir después de SecurityMiddleware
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

DATABASE_URL_RAW = config('DATABASE_URL', default=None)

if DATABASE_URL_RAW:
    print(f"✅ DATABASE_URL detectada: {DATABASE_URL_RAW[:15]}...")
    DATABASES = {
        'default': dj_database_url.parse(
            DATABASE_URL_RAW,
            conn_max_age=600,
            ssl_require=True 
        )
    }
else:
    print("❌ DATABASE_URL es None o vacía.")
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
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Lógica para Cloudinary (Similar a la BD)
# Solo usamos Cloudinary si no estamos construyendo y tenemos credenciales.
# CLOUDINARY_CLOUD_NAME se usa para verificar si las credenciales existen.
#CLOUDINARY_CLOUD_NAME = config('CLOUDINARY_CLOUD_NAME', default='')

# **MEDIA (Archivos subidos por el usuario)**
#if ENVIROMENT == 'production' or POSTGRES_LOCALLY == True:
DEFAULT_FILE_STORAGE = 'cloudinary_storage.storage.MediaCloudinaryStorage'
#else:
#    MEDIA_ROOT = BASE_DIR / 'media'
    
    # Configuración de Cloudinary
CLOUDINARY_STORAGE = {
    'CLOUD_NAME': env('CLOUD_NAME'),
    'API_KEY': env('API_KEY'),
    'API_SECRET': env('API_SECRET'),
    
    # 💡 FIX: Define carpetas explícitas para evitar conflictos de path
    # Todo lo subido por Media se guardará en la carpeta 'media_proyecto_ph' en Cloudinary
    'MEDIA_FOLDER': 'media_proyecto_ph', 
    # Todo lo subido por Static se guardará en la carpeta 'static_proyecto_ph' en Cloudinary
    'STATIC_FOLDER': 'static_proyecto_ph',
}
    
print("🚀 ALMACENAMIENTO: Cloudinary (Producción)")
    
# **ESTÁTICOS (CSS/JS)**
# Esto asegura que los archivos estáticos se sirvan desde Cloudinary en producción.
STATICFILES_STORAGE = 'cloudinary_storage.storage.StaticCloudinaryStorage'


#print("💾 ALMACENAMIENTO: Local/Build (Debug)")
    
    # **MEDIA (Archivos subidos por el usuario)**
#DEFAULT_FILE_STORAGE = 'django.core.files.storage.FileSystemStorage'
    
    # Configuración de Cloudinary "dummy"
#CLOUDINARY_STORAGE = {
   # 'CLOUD_NAME': 'dummy',
  #  'API_KEY': 'dummy',
  #  'API_SECRET': 'dummy',
#}
    
    # **ESTÁTICOS (CSS/JS)**
    # En local o durante el build, usamos Whitenoise
#STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'
    
# Configuración adicional para Whitenoise (generalmente recomendado)
WHITENOISE_MANIFEST_STRICT = False
WHITENOISE_MAX_AGE = 60 * 60 * 24 * 365  # Cache por un año
STATIC_URL = '/static/'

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