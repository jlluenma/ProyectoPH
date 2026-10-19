import os
import logging
from pathlib import Path
import dj_database_url
from decouple import config
from django.core.exceptions import ImproperlyConfigured

logger = logging.getLogger('django')

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# ----------------------------------------------------------------------
# 1. SEGURIDAD Y CONFIGURACIÓN DE ENTORNO
# ----------------------------------------------------------------------

# Detectar si estamos en construcción (Opcional, pero útil para estáticos)
# Usando 'True' en mayúsculas para ser consistente con el archivo original
IN_DOCKER_BUILD = os.environ.get('IN_DOCKER_BUILD', 'False') == 'True'

# Carga segura desde el archivo .env (o variables de entorno de Railway)
DEBUG = config('DEBUG', default=False, cast=bool)
SECRET_KEY = config('SECRET_KEY', default=None)
if not SECRET_KEY:
    # Solo se permite una clave de relleno en desarrollo local o durante el build de Docker.
    # En producción, arrancar sin SECRET_KEY permitiría falsificar sesiones.
    if DEBUG or IN_DOCKER_BUILD:
        SECRET_KEY = 'django-insecure-solo-desarrollo-local'
    else:
        raise ImproperlyConfigured('SECRET_KEY no está definida. Configúrala en .env o en Railway.')
ALLOWED_HOSTS = config('ALLOWED_HOSTS', default='127.0.0.1,localhost').split(',')


# Orígenes separados por coma (dominio propio, *.run.app de Cloud Run, etc.)
CSRF_TRUSTED_ORIGINS = [
    o.strip() for o in config(
        'CSRF_TRUSTED_ORIGINS',
        default='https://proyecto-ph-production.up.railway.app',
    ).split(',') if o.strip()
]

CSRF_FAILURE_VIEW = 'appPH.views.csrf_failure_view'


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
    'axes',               # Protección contra fuerza bruta en login
    'cloudinary_storage', # Necesario para el almacenamiento
    'cloudinary',         # Necesario para las funciones de API de Cloudinary
    
    # Custom Apps
    'appPH.apps.AppphConfig', 
]

# ----------------------------------------------------------------------
# 3. MIDDLEWARE
# ----------------------------------------------------------------------

MIDDLEWARE = [
    'ProyectoPH.health.HealthCheckMiddleware',
    'django.middleware.security.SecurityMiddleware',
    # WhiteNoise debe ir después de SecurityMiddleware
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'appPH.middleware.SuspensionMiddleware',
    'appPH.middleware.DemoMiddleware',
    'appPH.middleware.AccessLogMiddleware', # <--- Nuevo Logger Middleware
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'axes.middleware.AxesMiddleware',  # Debe ir al final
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
                'appPH.context_processors.demo_mode',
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
    logger.info("DATABASE_URL detectada.")
    DATABASES = {
        'default': dj_database_url.parse(
            DATABASE_URL_RAW,
            conn_max_age=600,
            ssl_require=True 
        )
    }
else:
    logger.info("DATABASE_URL no configurada. Usando SQLite local.")
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

# ----------------------------------------------------------------------
# 6. ARCHIVOS ESTÁTICOS Y MEDIA (Cloudinary - Compatible Django 5+)
# ----------------------------------------------------------------------

STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = str(BASE_DIR / 'staticfiles')
MEDIA_ROOT = str(BASE_DIR / 'media')

MEDIA_URL = '/media/'

# 1. Leemos las credenciales
CLOUDINARY_CLOUD_NAME = config('CLOUDINARY_CLOUD_NAME', default=config('CLOUD_NAME', default=None))
CLOUDINARY_API_KEY = config('CLOUDINARY_API_KEY', default=config('API_KEY', default=None))
CLOUDINARY_API_SECRET = config('CLOUDINARY_API_SECRET', default=config('API_SECRET', default=None))

# 2. Configuración Base de Cloudinary
if CLOUDINARY_CLOUD_NAME and CLOUDINARY_API_KEY and CLOUDINARY_API_SECRET:
    logger.info("Cloudinary configurado correctamente.")
    
    CLOUDINARY_STORAGE = {
        'CLOUD_NAME': CLOUDINARY_CLOUD_NAME,
        'API_KEY': CLOUDINARY_API_KEY,
        'API_SECRET': CLOUDINARY_API_SECRET,
    }

    # Definimos el backend de estáticos (Whitenoise es ideal para estáticos, Cloudinary para Media)
    static_backend = 'whitenoise.storage.CompressedManifestStaticFilesStorage'
    
    # 🛑 CONFIGURACIÓN NUEVA (DJANGO 4.2 / 5.0+)
    STORAGES = {
        "default": {
            # Esto asegura que TODOS los archivos generados (PDFs, Carnets) vayan a Cloudinary
            "BACKEND": "cloudinary_storage.storage.MediaCloudinaryStorage",
        },
        "staticfiles": {
            "BACKEND": static_backend,
        },
    }
    
    # Compatibilidad legacy
    DEFAULT_FILE_STORAGE = 'cloudinary_storage.storage.MediaCloudinaryStorage'
    
    logger.info("Almacenamiento media: Cloudinary.")

else:
    logger.warning("Cloudinary no configurado. Usando almacenamiento local.")
    
    # Configuración Local
    STORAGES = {
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
        },
        "staticfiles": {
            "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
        },
    }
    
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

# ----------------------------------------------------------------------
# BACKENDS DE AUTENTICACIÓN (Axes intercepta intentos de login)
# ----------------------------------------------------------------------
AUTHENTICATION_BACKENDS = [
    'axes.backends.AxesStandaloneBackend',   # Verifica lockout ANTES de autenticar
    'django.contrib.auth.backends.ModelBackend',  # Backend estándar de Django
]

# ----------------------------------------------------------------------
# DJANGO-AXES: Protección contra fuerza bruta
# ----------------------------------------------------------------------
AXES_FAILURE_LIMIT = 5               # Bloquear después de 5 intentos fallidos
AXES_COOLOFF_TIME = 0.5              # Desbloqueo automático después de 30 minutos (0.5 horas)
AXES_LOCKOUT_PARAMETERS = [['username', 'ip_address']]  # Bloquear por combinación usuario + IP
AXES_RESET_ON_SUCCESS = True         # Resetear contador al loguearse exitosamente
AXES_LOCKOUT_CALLABLE = 'appPH.views.axes_lockout_response'  # Vista personalizada de bloqueo
AXES_ENABLED = True

# ----------------------------------------------------------------------
# VALIDADORES DE CONTRASEÑA
# ----------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
     'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# ----------------------------------------------------------------------
# DRF: Throttling global para endpoints API
# ----------------------------------------------------------------------
REST_FRAMEWORK = {
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ],
    'DEFAULT_THROTTLE_RATES': {
        'anon': '20/minute',
        'user': '60/minute',
    }
}

# ----------------------------------------------------------------------
# TESSERACT OCR (Windows necesita ruta explícita)
# ----------------------------------------------------------------------
import platform
if platform.system() == 'Windows':
    TESSERACT_CMD = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

# ----------------------------------------------------------------------
# SEGURIDAD HTTP (Solo en producción)
# ----------------------------------------------------------------------
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31536000  # 1 año
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_BROWSER_XSS_FILTER = True
    X_FRAME_OPTIONS = 'DENY'

LANGUAGE_CODE = 'es-pe'
TIME_ZONE = 'America/Lima'
USE_I18N = True
USE_TZ = True 

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ----------------------------------------------------------------------
# 8. LOGGING (Optimizado para Railway / Docker)
# ----------------------------------------------------------------------
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s',
            'datefmt': '%Y-%m-%d %H:%M:%S',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'INFO',
    },
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'django.server': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'appPH': {  # Logger para nuestra app
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
    },
}