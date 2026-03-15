# Plan: Panel de Administración y Sistema de Permisos

> Branch: `feature/admin-panel-permissions`
> Estado: Planificación — no implementar sin confirmar cada fase

---

## 1. Problema Actual

### 1.1 Permisos hardcodeados por nombre de rol

El sistema tiene un modelo `Permiso` con M2M a `Rol`, y un método `tiene_permiso()` en `Usuario`, pero **casi no se usa**. La gran mayoría de checks son comparaciones directas de string:

```python
# Patrón actual (repetido ~30 veces en views.py)
rol_lower = usuario.idRolFK.nombreRol.lower()
if rol_lower == "administrador":
    ...
elif rol_lower in ["gerente de área", "gerente regional"]:
    ...
```

**Problemas:**
- Agregar un nuevo rol requiere tocar docenas de `if/elif` en views.py
- No se pueden personalizar permisos por rol desde la UI
- Typos en strings ("gerente de area" vs "gerente de área") causan bugs silenciosos
- No hay forma de dar permisos parciales (ej: un gerente regional que pueda aprobar usuarios pero no crear tiendas)

### 1.2 La paradoja del administrador-empleado

El flujo de registro actual es:

```
Signup → clean_dni() valida que Empleado existe con cargo gerencial
       → Signal post_save(User) crea Usuario con rol "Pendiente"
       → RegistroUsuarioForm.save() vincula Usuario ↔ Empleado
       → Admin aprueba → usuario.estado = True
```

**Paradoja:** Para tener un usuario `administrador`, esa persona debe:
1. Existir como `Empleado` con cargo gerencial en alguna `Tienda`
2. Pero un admin real (ej: Jorge, developer part-time) puede no ser empleado formal, o tener un cargo que no está en `cargos_validos`
3. `Usuario.clean()` valida que el rol esté en `ROLES_GERENCIALES`, lo cual incluye "administrador", pero el signup exige un empleado con cargo gerencial

**Resultado:** No se puede crear un administrador por el flujo normal. Solo se puede hacer desde Django admin o shell.

### 1.3 Sin panel de administración propio

El único acceso administrativo es el Django admin genérico (`/admin/`), que:
- No tiene la UI del sistema (sin Tailwind, sin dark mode, sin branding)
- No respeta la jerarquía de jurisdicción
- No tiene las validaciones de negocio
- No escala para operaciones masivas (sin importación bulk, sin filtros avanzados)

---

## 2. Jerarquía de Roles (Definitiva)

```
┌─────────────────────────────────────────────────────────┐
│                    ADMINISTRADOR                         │
│  Acceso total. No requiere empleado ni tienda.          │
│  Gestiona roles, permisos, configuración del sistema.   │
│  Ve todas las tiendas, todos los datos.                 │
├─────────────────────────────────────────────────────────┤
│                  GERENTE REGIONAL                        │
│  Supervisa múltiples Gerentes de Área.                  │
│  Jurisdicción: tiendas de sus subordinados directos     │
│  (via idJefeFK) + tiendas huérfanas con subordinados.   │
├─────────────────────────────────────────────────────────┤
│                  GERENTE DE ÁREA                         │
│  Supervisa múltiples Gerentes de Tienda.                │
│  Jurisdicción: tiendas de sus subordinados directos     │
│  (via idJefeFK) + tiendas huérfanas con subordinados.   │
│  Puede crear tiendas y asignar gerentes.                │
├─────────────────────────────────────────────────────────┤
│                  GERENTE DE TIENDA                       │
│  Gestiona una sola tienda.                              │
│  Jurisdicción: solo su tienda asignada.                 │
│  Crea auditorías, gestiona empleados de su tienda.      │
├─────────────────────────────────────────────────────────┤
│                ASISTENTE GERENCIAL                       │
│  Asiste al Gerente de Tienda.                           │
│  Jurisdicción: solo su tienda asignada.                 │
│  Mismos permisos que Gerente de Tienda (configurable).  │
├─────────────────────────────────────────────────────────┤
│                     PENDIENTE                            │
│  Sin acceso. Redirigido a /lobby/.                      │
│  Espera aprobación de un superior.                      │
└─────────────────────────────────────────────────────────┘
```

### Reglas de jurisdicción (ya implementadas, se mantienen)

| Rol | Ve tiendas de... |
|-----|-----------------|
| Administrador | Todas |
| Gerente Regional | Subordinados directos (idJefeFK) + huérfanas con subordinados |
| Gerente de Área | Subordinados directos (idJefeFK) + huérfanas con subordinados |
| Gerente de Tienda | Solo su tienda (via Empleado.idTiendaFK) |
| Asistente Gerencial | Solo su tienda (via Empleado.idTiendaFK) |
| Pendiente | Ninguna |

---

## 3. Sistema de Permisos Granulares

### 3.1 Catálogo de Permisos

Formato: `{entidad}_{accion}`

```
# Acceso al panel de administración
admin_panel              — Acceder a /panel-admin/

# Usuarios
usuario_ver              — Ver listado de usuarios
usuario_crear            — Crear usuarios (bypass signup)
usuario_editar           — Editar rol, estado, jefe de usuarios
usuario_aprobar          — Aprobar usuarios pendientes

# Tiendas
tienda_ver               — Ver listado de tiendas
tienda_crear             — Crear nuevas tiendas
tienda_editar            — Editar datos de tienda, asignar gerente
tienda_desactivar        — Desactivar tiendas (cascade empleados/usuarios)

# Empleados
empleado_ver             — Ver listado de empleados
empleado_crear           — Crear empleados individuales
empleado_editar          — Editar datos de empleados
empleado_importar        — Importar empleados desde Excel

# Carnets
carnet_ver               — Ver carnets
carnet_crear             — Crear/renovar carnets
carnet_importar          — Importar carnets desde Excel
carnet_escanear          — Escanear foto de carnet (Claude Vision)

# Auditorías
auditoria_ver            — Ver auditorías
auditoria_crear          — Iniciar nuevas auditorías
auditoria_editar         — Editar respuestas de auditorías activas
auditoria_configurar     — Gestionar TipoAuditoria, Categoria, Pregunta

# Checklist Municipal
checklist_ver            — Ver checklist
checklist_editar         — Responder checklist
checklist_configurar     — Gestionar ChecklistItems

# Roles y Permisos
rol_ver                  — Ver roles y sus permisos
rol_editar               — Modificar permisos de un rol

# Reportes
reporte_ver              — Ver reportes y dashboards
reporte_exportar         — Exportar PDF/Excel
```

### 3.2 Asignación por defecto por rol

| Permiso | Admin | Reg. | Área | Tienda | Asist. |
|---------|:-----:|:----:|:----:|:------:|:------:|
| admin_panel | x | | | | |
| usuario_ver | x | x | x | | |
| usuario_crear | x | | | | |
| usuario_editar | x | | | | |
| usuario_aprobar | x | x | x | | |
| tienda_ver | x | x | x | x | x |
| tienda_crear | x | | x | | |
| tienda_editar | x | | x | | |
| tienda_desactivar | x | | | | |
| empleado_ver | x | x | x | x | x |
| empleado_crear | x | | x | x | |
| empleado_editar | x | | x | x | |
| empleado_importar | x | | x | | |
| carnet_ver | x | x | x | x | x |
| carnet_crear | x | | x | x | x |
| carnet_importar | x | | x | x | |
| carnet_escanear | x | | x | x | x |
| auditoria_ver | x | x | x | x | x |
| auditoria_crear | x | | | x | x |
| auditoria_editar | x | | | x | x |
| auditoria_configurar | x | | | | |
| checklist_ver | x | x | x | x | x |
| checklist_editar | x | | | x | x |
| checklist_configurar | x | | | | |
| rol_ver | x | | | | |
| rol_editar | x | | | | |
| reporte_ver | x | x | x | x | x |
| reporte_exportar | x | x | x | | |

**Nota:** Esta es la configuración por defecto. Al usar permisos granulares, un admin puede dar `usuario_aprobar` a un Gerente de Tienda específico si lo necesita, sin cambiar el rol.

---

## 4. Solución a la Paradoja del Administrador

### Problema
Un administrador (ej: Jorge, developer part-time) necesita acceso total pero:
- No es empleado formal de una tienda
- No tiene cargo gerencial en el sistema
- `RegistroUsuarioForm.clean_dni()` bloquea el registro
- `Usuario.clean()` valida que el rol esté en `ROLES_GERENCIALES` (OK, admin está incluido)

### Solución: Doble vía de creación de usuarios

**Vía 1: Signup normal (sin cambios)** — Para gerentes y asistentes
```
Signup → DNI existe como Empleado con cargo gerencial → Rol "Pendiente" → Aprobación
```

**Vía 2: Creación directa por admin** — Para administradores y casos especiales
```
Admin panel → "Crear Usuario" → No requiere Empleado → Asigna rol directamente → Activo
```

### Cambios requeridos

1. **`Usuario.clean()`**: Permitir `idEmpleadoFK=null` si el rol es `administrador`
   ```python
   # Actual: bloquea si el rol no está en ROLES_GERENCIALES
   # Nuevo: solo bloquear si no es admin Y el rol no está en ROLES_GERENCIALES
   # Además: no exigir empleado si el rol es administrador
   ```

2. **Nuevo endpoint** `POST /api/admin/usuarios/crear/`:
   - Solo accesible con permiso `usuario_crear`
   - Crea User + Usuario en una transacción
   - `idEmpleadoFK` es opcional
   - Asigna rol directamente (no pasa por "Pendiente")
   - Asigna `idJefeFK` opcional

3. **Management command** `python manage.py crearadmin`:
   - Para bootstrap inicial (primer admin del sistema)
   - Pide username, email, password
   - Crea User + Usuario con rol administrador, estado=True, sin empleado

### Regla de negocio
> Un usuario con rol `administrador` NO requiere estar vinculado a un Empleado ni a una Tienda. Su jurisdicción es global. Para todos los demás roles, `idEmpleadoFK` es obligatorio.

---

## 5. Implementación: Opción C (Híbrido)

### Fase 0: Preparación (pre-requisito)

**0.1 Partir `views.py` en módulos**

```
appPH/
  views.py          → ELIMINAR (reemplazado por views/)
  views/
    __init__.py     → Re-exporta todo para que urls.py no cambie
    auth.py         → signin, signup, logout, lobby, csrf_failure, axes_lockout
    home.py         → home dashboard + helpers (get_tiendas_jurisdiccion, check_and_expire_audit)
    auditorias.py   → Panel auditorías, historial, detalle, APIs de auditoría
    carnets.py      → Panel carnets, APIs de carnet, import Excel, scan photo
    empleados.py    → Gestión empleados, API empleados, import Excel
    tiendas.py      → Gestión tiendas, API tiendas, create/deactivate
    usuarios.py     → Panel aprobación, API estado usuario, update perfil
    reportes.py     → PDF reports (auditoría, carnets)
    checklist.py    → Checklist municipal views + APIs
    admin_panel.py  → NUEVO: todas las vistas del panel admin
    utils.py        → NUEVO: mixins y decoradores compartidos (AdminRequiredMixin, etc.)
```

**0.2 Agregar `django-filter` a requirements**

```
pip install django-filter
```

Settings:
```python
INSTALLED_APPS += ['django_filters']
REST_FRAMEWORK['DEFAULT_FILTER_BACKENDS'] = ['django_filters.rest_framework.DjangoFilterBackend']
```

### Fase 1: Sistema de Permisos

**1.1 Migración de datos: crear permisos**

Management command `python manage.py seed_permisos` que:
- Crea todos los permisos del catálogo (sección 3.1)
- Asigna permisos por defecto a cada rol (sección 3.2)
- Idempotente: se puede correr múltiples veces sin duplicar

**1.2 Reemplazar checks hardcodeados**

Crear mixin/decorador que reemplace el patrón repetido:

```python
# ANTES (repetido ~30 veces)
rol_lower = usuario.idRolFK.nombreRol.lower()
if rol_lower == "administrador":
    ...

# DESPUÉS
# En views/utils.py
class PermisoRequeridoMixin:
    """Mixin para CBV que requieren un permiso específico."""
    permiso_requerido = None  # ej: 'tienda_crear'

    def dispatch(self, request, *args, **kwargs):
        usuario = getattr(request, '_usuario_cache', None)
        if not usuario:
            usuario = Usuario.objects.select_related('idRolFK').get(user=request.user)
            request._usuario_cache = usuario
        if not usuario.tiene_permiso(self.permiso_requerido):
            return Response({"error": "Sin permiso."}, status=403)
        return super().dispatch(request, *args, **kwargs)

# Para FBV
def permiso_requerido(permiso):
    """Decorador para function-based views."""
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            usuario = Usuario.objects.select_related('idRolFK').get(user=request.user)
            if not usuario.tiene_permiso(permiso):
                messages.error(request, "No tienes permiso para esta acción.")
                return redirect('home')
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator
```

**1.3 Actualizar `get_tiendas_jurisdiccion()`**

No cambia la lógica de jurisdicción (funciona bien), pero el admin se detecta por permiso en lugar de string:

```python
# ANTES
elif rol == "administrador":
    ids.update(Tienda.objects.values_list(...))

# DESPUÉS
# El admin tiene todos los permisos, incluyendo jurisdicción global
# Esto se resuelve porque al tener admin_panel, tiene tienda_ver, etc.
# La función sigue usando el rol para jurisdicción (es correcto)
# pero los views usan tiene_permiso() para acciones
```

### Fase 2: Panel Admin — Estructura Base

**2.1 Template base del admin**

`templates/html/admin/base-admin.html` extiende `base.html`:
- Sidebar con navegación a cada sección
- Header con breadcrumbs
- Área de contenido principal
- Solo accesible con permiso `admin_panel`

**2.2 Dashboard `/panel-admin/`**

Vista resumen con:
- Contadores: usuarios pendientes, carnets por vencer, auditorías activas
- Accesos rápidos a cada sección
- Últimas acciones del sistema

**2.3 Componentes reutilizables**

`templates/html/admin/partials/`:
- `_table.html` — Tabla con headers ordenables, búsqueda, paginación
- `_pagination.html` — Controles de paginación (prev/next + números)
- `_filters.html` — Panel de filtros colapsable
- `_bulk_actions.html` — Checkboxes + dropdown de acciones masivas
- `_sidebar.html` — Navegación lateral del admin

### Fase 3: CRUD de Usuarios y Roles

**3.1 Gestión de usuarios** `/panel-admin/usuarios/`
- Listado paginado con búsqueda (nombre, DNI, email)
- Filtros: rol, estado (activo/inactivo/pendiente), tienda
- Acciones: activar, desactivar, cambiar rol, asignar jefe
- Crear usuario (sin requerir empleado para admins)
- Ver detalle de usuario con historial

**3.2 Gestión de roles** `/panel-admin/roles/`
- Listado de roles con conteo de usuarios y permisos
- Editar permisos de un rol (checkboxes agrupados por entidad)
- No permitir eliminar roles con usuarios asignados

### Fase 4: Entidades con Paginación

Agregar a las vistas existentes:
- Server-side pagination (DRF `PageNumberPagination` / Django `Paginator`)
- Search via `SearchFilter` (nombre, DNI, código)
- Filter via `django-filter` (estado, tienda, fecha)
- Las URLs y templates existentes se mantienen, solo se mejoran

---

## 6. Management Command para Bootstrap

```bash
# Crear el primer administrador del sistema
python manage.py crearadmin --username jorge --email jorge@example.com

# Sembrar permisos y asignaciones por defecto
python manage.py seed_permisos
```

El comando `crearadmin`:
1. Pide password de forma segura (getpass)
2. Crea `User` con `is_staff=False` (no necesita Django admin)
3. Crea `Usuario` con rol "Administrador", `estado=True`, `idEmpleadoFK=None`
4. No pasa por `clean()` (usa `save(skip_validation=True)` o similar)

---

## 7. Orden de Ejecución

```
Fase 0.1 ✅ Partir views.py en módulos (10 módulos por dominio)
Fase 0.2 → Agregar django-filter (pendiente, se hará cuando se necesite en Fase 4)
Fase 1.1 ✅ Crear seed_permisos (28 permisos, 5 roles con asignación por defecto)
Fase 1.2 ✅ Reemplazar checks hardcodeados por tiene_permiso() (7 archivos, -78/+38 líneas)
Fase 1.3 ✅ Crear crearadmin command + fix Usuario.clean() para admin sin empleado
Fase 2   ✅ Panel admin base (dashboard + usuarios + roles con sidebar y dark mode)
Fase 3   ✅ CRUD usuarios + roles en panel admin (3 APIs, modales editar/crear, checkboxes permisos)
Fase 4   ✅ Paginación/búsqueda/filtros en vistas existentes (4 vistas mejoradas)
```

Cada fase es un commit independiente y desplegable. No se rompe funcionalidad existente en ningún paso.
