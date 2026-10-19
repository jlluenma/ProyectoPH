# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Sistema de Auditorias Pizza Hut — a web-based audit management system for Pizza Hut stores in Peru. Django 5.2 backend, Tailwind CSS v4 (CDN) frontend, deployed on Railway with PostgreSQL. Uses SQLite locally.

## Development Commands

```bash
# Start dev server (runs at http://127.0.0.1:8000/)
python manage.py runserver

# Run migrations
python manage.py makemigrations
python manage.py migrate

# Collect static files
python manage.py collectstatic --noinput

# Compile Tailwind CSS (local binary, Windows)
./tailwindcss.exe -i appPH/css_input/styles.css -o static/css/output.css --watch

# Run tests
python manage.py test

# Run a single test
python manage.py test appPH.tests.TestClassName.test_method_name

# Remote migration (Railway) — usar URL pública, NO railway run (no resuelve host interno)
DATABASE_URL="<DATABASE_PUBLIC_URL>" python manage.py migrate --no-input
```

## Architecture

### Django Structure
- **`ProyectoPH/`** — Django project package (settings, urls, wsgi)
- **`appPH/`** — Single Django app containing all business logic
- **`templates/`** — All HTML templates (`base.html` is the master layout)
- **`static/`** — CSS output, JSON geo-data (departamentos, provincias, distritos)

### URL Routing
All routes are centralized in `ProyectoPH/urls.py` (~81 patterns). There is **no** app-level `appPH/urls.py`. API endpoints are prefixed with `/api/` (audits, evidence, users, carnets, checklist, admin utilities). Page views use flat paths (`/panel-auditorias/`, `/historial-auditorias/`, etc.).

### Pagination, Search & Filters
Server-side pagination (Django `Paginator`) and GET-based filters are used across listing views:
- **historialAuditorias** — 10/page, AJAX "load more", filters by tienda + tipo auditoria
- **admin_usuarios** — 20/page, search (nombre, DNI), filters (estado, rol)
- **GestionEmpleadosView** — 25/page, search (nombre, DNI)
- **GestionTiendasView** — search by codigo/distrito/dirección
- **panelAprobacion** — 20/page
- **panelSoporte** — 10/page, filters (estado, categoría)
- **admin_soporte** — 20/page, filters (estado, categoría, prioridad)

### Models (`appPH/models/`)
Models are split into individual files (one per model, 15 total), re-exported via `__init__.py` star imports. Key naming convention:
- **PKs:** `idModelNamePK` (e.g., `idAuditoriaPK`)
- **FKs:** `idRelatedModelFK` (e.g., `idTiendaFK`)

Core domain: `Marca` > `Tienda` > `Empleado`. Audits flow: `TipoAuditoria` > `Categoria` > `Pregunta` > `Auditoria` > `DetalleAuditoria` > `Evidencia`. Municipality checklist: `ChecklistItem` > `ChecklistRespuesta` > `EvidenciaChecklist`. Auth: Django `User` ↔ `Usuario` (OneToOne) ↔ `Rol` ↔ `Permiso`. Support: `Ticket` (FK → `Usuario`).

`Usuario.idJefeFK` is a self-referential FK (related_name `subordinados`) enabling org hierarchy — Area Managers oversee Store Managers.

### Views (`appPH/views/`)
Views are split into a package with modules by domain, re-exported via `__init__.py` so `urls.py` imports remain unchanged:
- `helpers.py` — `get_tiendas_jurisdiccion()`, `check_and_expire_audit()`, `generate_pie_chart_svg()`
- `auth.py` — SignIn, signup, logout, lobby, suspendido_view, csrf_failure, axes_lockout
- `home.py` — Dashboard home
- `auditorias.py` — Panel, responder, historial, APIs (crear, finalizar, cancelar, evidencia, detalle)
- `checklist.py` — Checklist municipal APIs, carnets por tienda
- `carnets.py` — Panel carnets, CRUD carnets, import Excel, OCR scan photo
- `reportes.py` — PDF auditoría, PDF carnets
- `usuarios.py` — Panel aprobación, estado update, perfil edit, run_migrations
- `tiendas.py` — Gestión tiendas, crear, desactivar
- `empleados.py` — Gestión empleados, API, import Excel, consulta DNI
- `admin_panel.py` — Panel admin: dashboard, gestión usuarios, roles y permisos, suspensiones por GA
- `soporte.py` — Panel soporte usuario, admin gestión tickets, APIs crear/listar/actualizar tickets

Function-based views (camelCase) render pages; class-based DRF views (PascalCase, using `APIView` and `generics`) handle API endpoints. All protected with `@login_required` or `permission_classes = [IsAuthenticated]`.

Key helper functions: `get_tiendas_jurisdiccion()` (returns set of tienda IDs the user can access — includes subordinate stores and orphan stores with a direct subordinate), `check_and_expire_audit()` (auto-closes after 24h), `csrf_failure_view()` (redirects with warning), `axes_lockout_response()` (custom lockout view for brute-force protection), `generate_pie_chart_svg()` (SVG charts for PDF reports).

`CarnetImportExcelAPIView` (`POST /api/carnets/import-excel/`) — Bulk import carnets from `.xlsx` files. Detects columns dynamically by header name (DNI, Carnet de Sanidad, Fecha Expiración). Matches employees by DNI within the user's jurisdiction. Creates new carnets or updates expired ones; skips employees with valid carnets. Returns detailed summary (created/skipped/errors). Uses `openpyxl`.

`CarnetScanPhotoAPIView` (`POST /api/carnets/scan-photo/`) — OCR extraction from carnet photos using Tesseract (`pytesseract`). Receives an image, validates (magic bytes, 10MB limit, extension), converts to grayscale, caps at 4000px, runs OCR with `lang='spa'`. Extracts via regex: DNI (8 digits), código (CARNET N°), fecha emisión (Fecha Emi./Fec. Reg.), fecha vencimiento (Fecha Venc.), vigencia en meses. Calculates vencimiento from emisión + vigencia via `dateutil.relativedelta`. Looks up employee by DNI in user's jurisdiction. Returns `{datos_extraidos, empleado, carnet_existente}`. Throttled at 10 req/min. Requires `carnet_escanear` permission. Frontend flow: user takes photo from "Agregar/Renovar Carnet" button per employee, OCR pre-fills form fields, same photo is saved as carnet file attachment.

`EmpleadoImportExcelAPIView` (`POST /api/empleados/import-excel/`) — Bulk import employees from `.xlsx` files for a specific store. Requires `tienda_id` in form data. Filters Excel rows by store code (column `Tienda`) using numeric extraction — both DB value (`PH 030`) and Excel value (`PH 030 - CHICLAYO`) are reduced to their numeric part (`30`) for comparison. For each DNI: queries RENIEC API for full name (fallback: parses Excel `Colaborador` column). Maps cargo from `Cargo Irest`/`Cargo Micros` columns to system values. Skips existing employees. Security: same hardening as carnet import (magic bytes, zip bomb check, file size limit, jurisdiction validation).

### Serializers (`appPH/serializers.py`)
DRF serializers handle validation and atomic creation: `AuditoriaCreacionSerializer` (bulk-creates DetalleAuditoria), `EvidenciaSerializer`, `DetalleAuditoriaSerializer` (blocks changes to finalized audits), `CarnetSerializer` (date validation), `ChecklistRespuestaSerializer` (8 read-only fields from related ChecklistItem). Admin panel serializers: `AdminUsuarioEditSerializer` (editar rol/estado/jefe), `AdminUsuarioCreateSerializer` (crear usuario bypass signup, atómico User+Usuario), `AdminRolPermisosSerializer` (set permisos de un rol).

### Forms (`appPH/forms.py`)
- **`RegistroUsuarioForm`** — Validates DNI against `Empleado` table, auto-assigns role based on cargo, atomically creates both `User` and `Usuario`
- **`UsuarioUpdateForm`** — Syncs `User.username` with `Usuario.nombreUsuario`, prevents duplication

### Signals (`appPH/signals.py`)
Registered via `AppConfig.ready()`:
- `post_save(User)` → Creates default `Usuario` with "Pendiente" role
- `post_delete(Evidencia/Carnet)` → Cleans up files from Cloudinary/storage
- Django auth signals → Log login/logout/failure with IP addresses

### Middleware (`appPH/middleware.py`)
- `SuspensionMiddleware` — Blocks suspended users (`suspendido=True`) from accessing the system. Redirects pages to `/suspendido/`, returns 403 JSON for `/api/` calls. Exempt paths: `/suspendido/`, `/logout/`, `/static/`, `/media/`, `/` (signin).
- `AccessLogMiddleware` — Logs all requests (excluding `/static/` and `/media/`) with user, method, path, status, and duration.

### Frontend
- Tailwind CSS v4 loaded via CDN in `base.html` (not built/bundled)
- Vanilla JavaScript inline in templates, no framework
- AJAX via Fetch API for all REST endpoints
- Dark mode: class-based (`dark` on `<html>`), toggled via JS, stored in `localStorage`. Smooth transitions via `.transitioning` class on `<html>`

### Design System (UX Redesign v2)
**Color palette** — `stone-*` scale (warm gray) instead of `gray-*`. Custom colors in `base.html` tailwind config:
- `pizza-red: #D7000F`, `pizza-dark: #1a1a1a`, `pizza-bg: #FAFAF9`
- `surface: #FFFFFF`, `surface-alt: #F5F5F4`, `surface-dark: #1C1C1E`, `surface-dark-alt: #2C2C2E`
- Dark mode body: `bg-[#111]`, not `bg-gray-900`

**Component patterns:**
- Cards: `bg-white dark:bg-stone-900 rounded-2xl ring-1 ring-stone-200/80 dark:ring-stone-800` (no `shadow-sm border`)
- Inputs: `ring-1 ring-stone-200 dark:ring-stone-700 border-0` with `focus:ring-2 focus:ring-pizza-red`
- Back-links: `&larr; Text` (HTML entity), NOT SVG arrow icons
- Buttons: `font-semibold` (not `font-bold`), no `shadow-md`
- Empty states: circle with count/text, NOT large SVG icons
- Section labels: `text-xs font-bold text-stone-400 uppercase tracking-widest`
- Module cards on home: colored bar (`w-8 h-1 bg-{color}-500 rounded-full`) as identifier, NOT icon+arrow

**Icon policy:** Minimal icon usage. Use typography, color, spacing, and layout to communicate hierarchy. Icons only where there's genuine ambiguity (e.g., loading spinners). Never decorate every button/card/action with SVG icons — that creates a generic AI-generated look.

**Nav:** Compact h-14, backdrop-blur, text-only dropdown menu items (no icons per item). Escape key closes menu.

## Key Business Rules

- **Audit scoring:** `resultado = (cumple / total) * 100`. For "Tolerancia Cero" type, any "No Cumple" answer sets score to 0
- **Audit versioning:** `Auditoria.save()` auto-assigns version and deactivates duplicate active audits for the same store+version
- **Audit expiry:** Active audits expire after 24 hours (checked via `check_and_expire_audit()`). Uses `update()` (not `save()`) to bypass validation on force-close
- **Audit closure validation:** On finalization, `Auditoria.clean()` validates all questions requiring evidence have evidence OR a detalle comment
- **DetalleAuditoria.verificacion:** Integer field — 1=Cumple, 2=No Cumple, 3=No Aplica
- **Image uploads:** All images auto-compressed to WebP (max 1000px, quality 75) via `comprimir_imagen_webp()` in `utils.py`. EXIF rotation applied. Names truncated to 30 chars
- **User registration:** New users get "Pendiente" role, must be approved via panel before accessing the system. Registration validates DNI against active employees with gerencial/assistant cargo
- **DNI lookup:** `ConsultaDNIView` calls external API (`apiperu.dev`) to auto-populate employee data from Peru's national ID database

## Auth & Roles

Users start as "Pendiente" after signup (redirected to `/lobby/`). Roles: `administrador`, `gerente regional`, `gerente de area`, `gerente de tienda`, `asistente gerencial`, `pendiente`. Permissions checked via `usuario.tiene_permiso('nombre')` querying `Rol.permisos` ManyToMany.

Multi-tenancy: role-based tienda access — store managers see their store, area/regional managers see multiple stores via `idJefeFK` hierarchy. Orphan stores (no `idGerenteFK`) are visible only to the area/regional manager who has a direct subordinate (`idJefeFK`) working in that store.

### Role Hierarchy (top → bottom)

| Rol | Jurisdicción | Requiere Empleado |
|-----|-------------|:-----------------:|
| Administrador | Todas las tiendas | NO |
| Gerente Regional | Tiendas de subordinados directos + huérfanas con subordinados | Sí |
| Gerente de Área | Tiendas de subordinados directos + huérfanas con subordinados | Sí |
| Gerente de Tienda | Solo su tienda (via Empleado.idTiendaFK) | Sí |
| Asistente Gerencial | Solo su tienda (via Empleado.idTiendaFK) | Sí |
| Pendiente | Ninguna | Sí |

### Permission System

32 permisos granulares con formato `{entidad}_{accion}` (ej: `usuario_editar`, `tienda_crear`, `carnet_escanear`) asignados a roles via M2M `Rol.permisos`. Creados y asignados por defecto via `python manage.py seed_permisos` (idempotente). Verificación: `usuario.tiene_permiso('permiso')`. Catálogo completo en `docs/PLAN-ADMIN-PANEL.md` sección 3, seed data en `appPH/management/commands/seed_permisos.py`.

**Estado:** Todos los checks de autorización usan `tiene_permiso()`. Los checks de jurisdicción (data-scoping: qué datos ve cada rol) permanecen basados en `rol_lower` por diseño, centralizados en `get_tiendas_jurisdiccion()` y queries de cada vista.

**Admin sin empleado:** `Usuario.clean()` permite `idEmpleadoFK=null` para rol administrador. Para todos los demás roles, `idEmpleadoFK` es obligatorio. Comando bootstrap: `python manage.py crearadmin --username jorge`.

### Admin Panel (`/panel-admin/`)

Panel de administración accesible con permiso `admin_panel` (solo administradores por defecto):
- **Dashboard** (`/panel-admin/`) — KPIs (pendientes, activos, tiendas, carnets), acciones rápidas, distribución de roles
- **Usuarios** (`/panel-admin/usuarios/`) — Tabla paginada con filtros (estado, rol) y búsqueda (nombre, DNI). CRUD completo: botón editar por fila (modal: cambiar rol, estado, jefe), botón crear usuario (modal: bypass signup, asigna rol directamente, activo inmediato)
- **Roles** (`/panel-admin/roles/`) — Permisos por rol con checkboxes editables (si tiene `rol_editar`). Guardar/deshacer inline. Sin permiso: solo vista con iconos check/x

- **Suspensiones** (`/panel-admin/suspensiones/`) — Lista de Gerentes de Area con sus grupos de tiendas. Toggle para suspender/reactivar acceso por falta de pago. Cascada: al suspender un GA, se suspenden todos los usuarios de sus tiendas y subordinados directos. Al reactivar, solo se reactivan los que fueron suspendidos por esa accion (via `suspendidoPor` FK).

APIs admin: `PATCH /api/admin/usuarios/<pk>/editar/` (requiere `usuario_editar`), `POST /api/admin/usuarios/crear/` (requiere `usuario_crear`), `PATCH /api/admin/usuarios/<pk>/toggle-demo/` (requiere `usuario_editar`, toggle `esDemo`), `PATCH /api/admin/roles/<pk>/permisos/` (requiere `rol_editar`), `POST /api/admin/suspensiones/<pk>/toggle/` (requiere `suspension_gestionar`). Protección: no se puede editar el propio rol/estado ni el propio modo demo.

Templates en `templates/html/admin/`. Base layout: `base-admin.html` extiende `base.html` con sidebar y breadcrumbs. Plan completo en `docs/PLAN-ADMIN-PANEL.md`.

### Suspension System

Model fields: `Usuario.suspendido` (BooleanField) y `Usuario.suspendidoPor` (FK a self). Separate from `estado` to track non-payment suspensions independently. `SuspensionMiddleware` blocks access at middleware level. Login also checks `suspendido` before granting access. Permiso: `suspension_gestionar` (32 permisos totales). Only Gerentes de Area can be targeted for suspension cascade.

### Demo Mode

Read-only mode for presenting the system to potential clients. Model field: `Usuario.esDemo` (BooleanField, default=False).

**Middleware:** `DemoMiddleware` (after `SuspensionMiddleware` in settings) intercepts all write methods (POST/PUT/PATCH/DELETE) for demo users. Returns 403 JSON with `{"demo": true}` for `/api/` calls, redirects with `messages.warning` for page requests. `/logout/` is exempt. Both `SuspensionMiddleware` and `DemoMiddleware` share a cached `cuenta_usuario` via `_get_perfil(request)` to avoid duplicate DB queries per request.

**Frontend:** Context processor `appPH.context_processors.demo_mode` injects `es_demo` into all templates. `base.html` shows a persistent amber banner and monkey-patches `window.fetch` to display toast notifications on 403 responses with `data.demo === true`.

**Admin toggle:** `esDemo` is read-only in `AdminUsuarioEditSerializer`. Dedicated endpoint `PATCH /api/admin/usuarios/<pk>/toggle-demo/` (`AdminToggleDemoAPIView`, requires `usuario_editar`) flips `esDemo`. Cannot toggle your own flag. Admin usuarios modal has a switch toggle that calls this endpoint directly.

**Command:** `python manage.py creardemo --username demo` (default password: `demo`, default role: Administrador). Uses `User.objects.create_user()` + updates the signal-created `Usuario` (bypasses `clean()`). Does not echo password in output.

**Production credentials:** `demo` / `demo` (Administrador, esDemo=True).

### Support Ticket System

In-platform support system for users to contact the admin (developer). Model: `Ticket` with fields: `categoria` (bug/mejora/consulta/otro), `prioridad` (baja/media/alta), `estado` (abierto/en_progreso/resuelto/cerrado), `asunto`, `descripcion`, `captura` (optional screenshot), `respuestaAdmin`, `fechaCierre`.

**User panel** (`/soporte/`) — List own tickets + create new ones via modal. Filters by estado/categoria. Requires `soporte_crear` permission.

**Admin panel** (`/panel-admin/soporte/`) — Table of all tickets with filters (estado/categoria/prioridad). Click "Gestionar" to open modal: view full detail, change estado, write respuestaAdmin. Requires `soporte_gestionar` permission. Setting estado to resuelto/cerrado auto-sets `fechaCierre`.

**APIs:** `POST /api/soporte/` (create ticket), `GET /api/soporte/list/` (list tickets — own for users, all for admins with `soporte_gestionar`), `PATCH /api/admin/soporte/<pk>/` (admin update estado/respuesta).

**Permissions:** `soporte_crear`, `soporte_ver`, `soporte_gestionar` (3 new, total 32). All active roles get crear+ver; only Administrador gets gestionar.

**UI integration:** Floating support button (red "?" FAB, bottom-right) on all authenticated pages with popover. "Contactar soporte" link in navbar dropdown. "Contactar Soporte" card in home page. KPI + quick action in admin dashboard. "Soporte" link with badge in admin sidebar.

## Security

### Brute-force protection (django-axes)
Login is protected via `django-axes`. After 5 failed attempts (per username+IP combination), the account is locked for 30 minutes. Config in `settings.py` (`AXES_*` settings). Custom lockout view: `axes_lockout_response()` in `views.py`. The `signin.html` template shows a lockout alert and disables the submit button when blocked.

### Password validators
`AUTH_PASSWORD_VALIDATORS` enforces minimum 8 characters, no common passwords, no purely numeric passwords, and no similarity to username.

### API throttling (DRF)
Global rate limiting via `REST_FRAMEWORK` settings: anonymous users 20 req/min, authenticated users 60 req/min.

### Jurisdiction validation (`get_tiendas_jurisdiccion`)
All API endpoints validate that the requesting user has jurisdiction over the resource. The function `get_tiendas_jurisdiccion(user)` returns the set of tienda IDs the user can access:
- **Admins:** all stores
- **Store managers/assistants:** their own store
- **Area/regional managers:** stores where their subordinates are assigned as gerente (`idGerenteFK__idJefeFK=usuario`), PLUS orphan stores (no gerente) where they have a direct subordinate working (`empleado__usuario_sistema__idJefeFK=usuario`). **IMPORTANT:** In ORM filter lookups, use `empleado__` (query name), NOT `empleado_set__`. The `_set` suffix is only for Python manager access on instances (e.g., `tienda.empleado_set.all()`).

### Security conventions
- Never use `|safe` in templates unless rendering server-generated content (e.g., SVG in PDF reports only)
- Never expose `str(e)` in API responses — log internally with `logger.error()`, return generic message to client
- Never use bare `except:` — always catch specific exception types
- Never use `print()` — use `logger` (`logging.getLogger('appPH')`) for all diagnostic output
- API error responses use generic messages: `"Error interno del servidor."`, not exception details

## Database

- **Local:** SQLite (`db.sqlite3`) — used when `DATABASE_URL` env var is absent
- **Production:** PostgreSQL via `DATABASE_URL` with SSL (`conn_max_age=600`)
- **Media storage:** Cloudinary when credentials are set, otherwise local `media/` directory

## Environment Variables (`.env`, never committed)

Required: `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`. Optional: `DATABASE_URL`, `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET`, `APIPERU_TOKEN` (DNI lookup API). Template in `.env.example`.

`SECRET_KEY` has no production fallback: `settings.py` raises `ImproperlyConfigured` if it is missing, unless `DEBUG=True` or `IN_DOCKER_BUILD=True` (then a `django-insecure-` placeholder is used).

## Repo hygiene

Never commit `db.sqlite3`, `node_modules/`, `__pycache__/`, `media/`, `.claude/settings.local.json` or commercial documents (`.docx`/`.xlsx`/`.pdf`) — all are in `.gitignore`. One-off manual scripts go in `scripts/`, not the repo root.

**Local Windows note:** WeasyPrint needs GTK libraries; without them `manage.py check` fails with `cannot load library 'gobject-2.0-0'`. Install GTK for Windows, or stub `weasyprint` via `PYTHONPATH` just to run checks.

## Key Dependencies

Django 5.2, djangorestframework, django-axes (brute-force protection), Pillow (image processing), WeasyPrint (PDF generation — requires Cairo/Pango system deps), dj-database-url, cloudinary + django-cloudinary-storage, whitenoise (static serving), gunicorn, python-decouple, openpyxl (Excel import for carnets), pytesseract + tesseract-ocr (OCR for carnet photos — system dep installed via Dockerfile, Windows needs manual install).

## Deployment

Railway (project `energetic-passion`, service `Proyecto-PH`) builds the root **`Dockerfile`** (there is no Procfile). The image is container-ready for Cloud Run: Python 3.11-slim + WeasyPrint/Tesseract system deps, `collectstatic` at build time with `IN_DOCKER_BUILD=True` (allows the placeholder SECRET_KEY, no DB), non-root user, gunicorn on `$PORT` (default 8080) with `GUNICORN_WORKERS` (default 2). `entrypoint.sh` migrates on start only if `MIGRATE_ON_START` is `1` (default, what Railway uses); on Cloud Run set it to `0` and run migrations as a Job. `entrypoint.sh` must stay executable (git mode 100755) and LF (`.gitattributes`). `.dockerignore` keeps `db.sqlite3`, `.env`, `node_modules`, `media/` and docs out of the image.

Health check: `ProyectoPH/health.py` answers `/healthz/` first in `MIDDLEWARE` (before host validation and SSL redirect, no DB access).

**IMPORTANT:** `railway run` executes locally and CANNOT resolve `postgres.railway.internal`. To run migrations on production, use the public DATABASE_URL (`DATABASE_PUBLIC_URL` from the Postgres service variables). The `logout_view` has a `try/except` around `logout()` with fallback to `session.flush()` to prevent axes DB errors from breaking logout.

CSRF trusted origins come from `CSRF_TRUSTED_ORIGINS` (comma-separated; default `https://proyecto-ph-production.up.railway.app`). Dependencies in `requirements.txt` are all pinned. WhiteNoise serves static files with 1-year cache (`WHITENOISE_MANIFEST_STRICT = False`). Timezone: `America/Lima`, language: `es-pe`.

## Roadmap & Future Plans

**Product direction (Jorge, 2026-10-19):** this project becomes a **management system for companies with branches**, used by **several brands under a subscription**. Audits become one module of it. The repo/app names (`ProyectoPH`, `appPH`) and the Pizza Hut branding (148 refs, `pizza-red`) are provisional and will change; the new name is not decided. In new code, nothing Pizza Hut–specific: brand data goes in the DB (`Marca`) or env vars. Undecided: one DB per brand (like crm-clinica's "modelo B") vs a shared DB scoped by `Marca`. No current clients.

- **Excel to Web Transition**: See `docs/PLAN-EVOLUCION-EXCEL.md` for the strategic roadmap of migrating the corporate managers from legacy Excel tools to the web platform, including proposals for:
  - Gerencial Dashboards (Metrics & averages)
  - Exports (CSV/Excel data dumps)
  - Action Plans (Ticketing system for non-compliant audit answers)

## Conventions

- Templates use kebab-case filenames (`panel-auditorias.html`)
- Model files use PascalCase matching the class (`Auditoria.py`)
- `full_clean()` called in model `save()` for validation
- `transaction.atomic()` for multi-step operations
- `select_related()` / `prefetch_related()` used to avoid N+1 queries
- Signals in `signals.py` registered via `AppConfig.ready()`
- Logger name: `appPH`
- PDF templates (`reporte_auditoria.html`, `reporte_carnets_pdf.html`) use hardcoded CSS — never apply dark mode classes to them
- Dark mode pattern: `bg-white dark:bg-stone-900` for cards, `text-stone-900 dark:text-stone-100` for primary text, `dark:bg-stone-800` for alt surfaces
- Language: Spanish for UI, variable names, and comments throughout the codebase
- Upload paths follow pattern: `{MARCA}/{CODIGO}/evidencias/{YYYY}/{MM}/{filename}.webp`
- Constants in `appPH/constantes.py` (e.g., `ROLES_GERENCIALES` list)
