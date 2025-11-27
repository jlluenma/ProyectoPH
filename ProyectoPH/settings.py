import os
from pathlib import Path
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

# ==============================================================================
# 🕵️‍♂️ ZONA DE DIAGNÓSTICO FORENSE (DEBUG)
# ==============================================================================
print("\n" + "="*50)
print("🔍 INICIANDO DIAGNÓSTICO DE VARIABLES DE ENTORNO")
print("="*50)

# 1. Listar todas las llaves que parecen relacionadas (sin mostrar valores secretos)
keys_cloud = [k for k in os.environ.keys() if 'CLOUD' in k or 'API' in k or 'KEY' in k]
print(f"🔑 Llaves encontradas en el sistema (os.environ): {keys_cloud}")

# 2. Prueba de lectura directa con os.getenv vs config()
test_cloud_name_os = os.getenv('CLOUDINARY_CLOUD_NAME')
test_cloud_name_decouple = config('CLOUDINARY_CLOUD_NAME', default=None)

print(f"🧪 Test lectura 'CLOUDINARY_CLOUD_NAME':")
print(f"   -> Vía os.getenv: {'[TIENE VALOR]' if test_cloud_name_os else '[VACÍO/NONE]'}")
print(f"   -> Vía config():  {'[TIENE VALOR]' if test_cloud_name_decouple else '[VACÍO/NONE]'}")

if test_cloud_name_decouple:
    print(f"   -> Valor detectado: {test_cloud_name_decouple}")
else:
    print("   -> ⚠️ LA VARIABLE NO SE ESTÁ LEYENDO.")

print("="*50 + "\n")
# ==============================================================================


# 1. Leemos las credenciales con FALLBACK
CLOUDINARY_CLOUD_NAME = config('CLOUDINARY_CLOUD_NAME', default=config('CLOUD_NAME', default=None))
CLOUDINARY_API_KEY = config('CLOUDINARY_API_KEY', default=config('API_KEY', default=None))
CLOUDINARY_API_SECRET = config('CLOUDINARY_API_SECRET', default=config('API_SECRET', default=None))

# 2. Configuración Base de Cloudinary (si existen credenciales)
if CLOUDINARY_CLOUD_NAME and CLOUDINARY_API_KEY and CLOUDINARY_API_SECRET:
    print(f"🚀 CREDENCIALES ACEPTADAS. Cloud Name: {CLOUDINARY_CLOUD_NAME}")
    
    CLOUDINARY_STORAGE = {
        'CLOUD_NAME': CLOUDINARY_CLOUD_NAME,
        'API_KEY': CLOUDINARY_API_KEY,
        'API_SECRET': CLOUDINARY_API_SECRET,
    }

    # --- CONFIGURACIÓN DE MEDIA ---
    DEFAULT_FILE_STORAGE = 'cloudinary_storage.storage.MediaCloudinaryStorage'
    print("✅ STORAGE: Configurado a MediaCloudinaryStorage (Nube)")

    # --- CONFIGURACIÓN DE STATIC ---
    if not IN_DOCKER_BUILD:
        STATICFILES_STORAGE = 'cloudinary_storage.storage.StaticCloudinaryStorage'
    else:
        STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

else:
    # Fallback si no hay credenciales
    print("⚠️  ALERTA: FALLO EN LA DETECCIÓN DE CREDENCIALES.")
    
    DEFAULT_FILE_STORAGE = 'django.core.files.storage.FileSystemStorage'
    STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'
    
    CLOUDINARY_STORAGE = {
        'CLOUD_NAME': 'dummy',
        'API_KEY': 'dummy',
        'API_SECRET': 'dummy',
    }

# Configuración adicional para Whitenoise
WHITENOISE_MANIFEST_STRICT = False
WHITENOISE_MAX_AGE = 60 * 60 * 24 * 365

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