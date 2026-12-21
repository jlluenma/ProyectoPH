# Sistema de Auditorías para Tiendas

Plataforma web para gestionar auditorías operativas en cadenas de tiendas o franquicias. Los gerentes ejecutan auditorías desde el celular con evidencia fotográfica, y la gerencia ve resultados, historial y reportes en PDF por tienda y por jurisdicción.

**Estado actual:** El proyecto ya no está en producción. Se eliminaron algunos archivos y funcionalidades no utilizadas durante su ciclo de vida.

## Funcionalidades

- **Auditorías**: cuestionarios por tipo y categoría, puntaje automático (incluye la modalidad "Tolerancia Cero"), evidencia fotográfica obligatoria según la pregunta y cierre automático a las 24 h.
- **Reportes PDF**: reporte por auditoría con gráficos y reporte de carnets de sanidad.
- **Carnets de sanidad**: registro, vencimientos, importación desde Excel y lectura por OCR de la foto del carnet.
- **Empleados y tiendas**: importación desde Excel y autocompletado de datos por DNI (RENIEC vía apiperu.dev).
- **Roles y jurisdicción**: jerarquía Administrador → Gerente Regional → Gerente de Área → Gerente de Tienda → Asistente, con 32 permisos granulares editables desde el panel.
- **Panel de administración**: usuarios, roles y permisos, y suspensiones en cascada por falta de pago.
- **Soporte**: sistema de tickets dentro de la plataforma.
- **Modo demo**: usuario de solo lectura para presentar el sistema a clientes potenciales.
- **Seguridad**: protección contra fuerza bruta (django-axes), throttling de la API, validación de archivos subidos y HTTPS/HSTS en producción.

## Stack

| Capa | Tecnología |
|---|---|
| Backend | Django 5.2, Django REST Framework |
| Frontend | Plantillas Django, Tailwind CSS v4, JavaScript vanilla |
| Base de datos | PostgreSQL (producción), SQLite (local) |
| Archivos | Cloudinary (imágenes comprimidas a WebP) |
| PDF / OCR | WeasyPrint, Tesseract |
| Deploy | Railway (Docker + Gunicorn + WhiteNoise) |

## Capturas de pantalla

*El proyecto ya tiene capturas incluidas en la carpeta `images/`. Levanta el proyecto en local (`python manage.py runserver`) si deseas generar nuevas capturas, o usa las que ya vienen pre-cargadas.*

### Capturas incluidas

| Ruta | Descripción | Imagen |
|---|---|---|
| `/` / `/home/` | Página principal / dashboard después de iniciar sesión | ![](./images/home.png) |
| `/accounts/login/` | Pantalla de inicio de sesión | ![](./images/login.png) |
| `/signup/` | Registro de nueva cuenta | ![](./images/signup.png) |
| `/panel-auditorias/` | Panel de auditorías | ![](./images/panel-auditorias.png) |
| `/panel-carnets/` | Panel de carnets de sanidad | ![](./images/panel-carnets.png) |

### Estructura de la carpeta `images`

Todas las imágenes están en la raíz del repositorio en `images/` y se muestran con rutas relativas desde el `README.md`. Para agregar nuevas capturas:

1. Toma capturas de pantalla mientras el servidor está corriendo
2. Guarda los archivos en `images/` (misma carpeta que el `README.md`)
3. Usa la sintaxis Markdown mostrada abajo

### Sintaxis Markdown para agregar o reemplazar imágenes

```markdown
![Dashboard](./images/home.png)
![Login](./images/login.png)
![Signup](./images/signup.png)
![Panel Auditorías](./images/panel-auditorias.png)
![Panel Carnets](./images/panel-carnets.png)
```

*Las rutas son relativas al archivo `README.md`. El repositorio incluye actualmente 5 capturas representativas de las principales funcionalidades del sistema.*

---

## Correr en local

Requisitos: Python 3.11+ y [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) (solo para el escaneo de carnets).

```bash
python -m venv venv
venv\Scripts\activate            # Windows  (Linux/Mac: source venv/bin/activate)
pip install -r requirements.txt

cp .env.example .env              # completar SECRET_KEY y dejar DEBUG=True
python manage.py migrate
python manage.py seed_permisos    # roles y permisos por defecto
python manage.py crearadmin --username admin
python manage.py runserver
```

La app queda en http://127.0.0.1:8000/. Sin `DATABASE_URL` usa SQLite, y sin las credenciales de Cloudinary guarda los archivos en `media/`.

Para crear un usuario de demostración de solo lectura: `python manage.py creardemo --username demo`.

## Variables de entorno

Están todas en [`.env.example`](.env.example). En producción `SECRET_KEY` es obligatoria: la app no arranca sin ella.

## Estructura

```
ProyectoPH/   configuración Django (settings, urls)
appPH/        app principal: models/, views/, serializers, middleware, signals
templates/    plantillas HTML (base.html es el layout principal)
static/       CSS compilado y datos geográficos (departamentos, provincias, distritos)
scripts/      utilidades sueltas para pruebas manuales
docs/         planes de funcionalidades (panel admin, soporte, migración desde Excel)
```

La documentación técnica detallada (modelos, reglas de negocio, permisos) está en la propia aplicación.
