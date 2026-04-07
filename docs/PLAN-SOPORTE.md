# Plan: Sistema de Soporte y Contacto In-Platform

## Objetivo

Permitir que los usuarios de la plataforma contacten al desarrollador/administrador para reportar bugs, errores, solicitar mejoras, hacer consultas, etc. Inspirado en los patrones de soporte de plataformas corporativas (Zendesk, Freshdesk, Jira Service Management, Intercom).

## Decisiones de diseño

- **Tickets estructurados** (no chat en vivo): el admin gestiona a su ritmo, queda historial trazable.
- **Categorización** para clasificar reportes y priorizar.
- **Captura de pantalla** opcional para reportes de bugs.
- **Respuesta del admin** visible para el usuario, con tracking de estado.
- **Sin notificaciones por email** en v1 — el admin revisa el panel, el usuario ve sus tickets.

---

## 1. Modelo: Ticket

**Archivo:** `appPH/models/Ticket.py`

```python
class Ticket(models.Model):
    CATEGORIAS = [
        ('bug', 'Error / Bug'),
        ('mejora', 'Solicitud de mejora'),
        ('consulta', 'Consulta'),
        ('otro', 'Otro'),
    ]
    PRIORIDADES = [
        ('baja', 'Baja'),
        ('media', 'Media'),
        ('alta', 'Alta'),
    ]
    ESTADOS = [
        ('abierto', 'Abierto'),
        ('en_progreso', 'En progreso'),
        ('resuelto', 'Resuelto'),
        ('cerrado', 'Cerrado'),
    ]

    idTicketPK = models.AutoField(primary_key=True)
    idUsuarioFK = models.ForeignKey('Usuario', on_delete=models.CASCADE, related_name='tickets')
    categoria = models.CharField(max_length=20, choices=CATEGORIAS)
    prioridad = models.CharField(max_length=10, choices=PRIORIDADES, default='media')
    estado = models.CharField(max_length=15, choices=ESTADOS, default='abierto')
    asunto = models.CharField(max_length=150)
    descripcion = models.TextField()
    captura = models.ImageField(upload_to='soporte/capturas/', null=True, blank=True)
    respuestaAdmin = models.TextField(null=True, blank=True)
    fechaCreacion = models.DateTimeField(auto_now_add=True)
    fechaActualizacion = models.DateTimeField(auto_now=True)
    fechaCierre = models.DateTimeField(null=True, blank=True)
```

## 2. Vistas y URLs

### Vista de usuario

| Ruta | Vista | Tipo | Descripción |
|------|-------|------|-------------|
| `/soporte/` | `panelSoporte` | FBV | Lista de tickets propios + botón crear |
| `POST /api/soporte/` | `TicketCreateAPIView` | APIView | Crear ticket (con captura opcional) |
| `GET /api/soporte/` | `TicketListAPIView` | APIView | Listar tickets propios (paginado) |

### Vista de admin

| Ruta | Vista | Tipo | Descripción |
|------|-------|------|-------------|
| `/panel-admin/soporte/` | `admin_soporte` | FBV | Tabla de todos los tickets + filtros |
| `PATCH /api/admin/soporte/<pk>/` | `AdminTicketUpdateAPIView` | APIView | Cambiar estado, responder |

## 3. Permisos (agregar a seed_permisos)

| Permiso | Descripción | Roles por defecto |
|---------|-------------|-------------------|
| `soporte_crear` | Crear tickets de soporte | Todos los activos |
| `soporte_ver` | Ver tickets propios | Todos los activos |
| `soporte_gestionar` | Ver todos, responder, cambiar estado | Administrador |

Total: 29 → 32 permisos.

## 4. Templates

| Archivo | Extiende | Descripción |
|---------|----------|-------------|
| `templates/html/soporte.html` | `base.html` | Panel usuario: lista + modal crear |
| `templates/html/admin/soporte.html` | `base-admin.html` | Panel admin: tabla + modal detalle/responder |

## 5. Flujo

```
Usuario                         Admin
   │                              │
   ├─ Crea ticket ──────────────▶ │
   │   (categoría, asunto,        │
   │    descripción, captura)     │
   │                              │
   │                              ├─ Ve ticket en panel admin
   │                              ├─ Cambia estado a "en_progreso"
   │                              ├─ Escribe respuesta
   │                              ├─ Cambia estado a "resuelto"
   │                              │
   │◀─ Ve respuesta y estado ─────┤
   │   actualizado en su panel    │
   │                              │
   ├─ (Puede crear más tickets)   │
```

## 6. Integración en UI existente

- **Navbar:** Link "Soporte" en dropdown del usuario
- **Home (`index.html`):** Card de módulo con contador de tickets abiertos
- **Admin dashboard:** KPI de tickets pendientes + link a gestión
- **Admin sidebar (`base-admin.html`):** Link a `/panel-admin/soporte/`

## 7. Diseño UI

Sigue el Design System existente:
- Cards: `bg-white dark:bg-stone-900 rounded-2xl ring-1 ring-stone-200/80 dark:ring-stone-800`
- Inputs: `ring-1 ring-stone-200 dark:ring-stone-700 border-0` + `focus:ring-2 focus:ring-pizza-red`
- Badges de estado con colores: verde (resuelto), azul (en progreso), amarillo (abierto), gris (cerrado)
- Badges de categoría: rojo (bug), morado (mejora), azul (consulta), gris (otro)
- Badges de prioridad: rojo (alta), amarillo (media), verde (baja)
- Back-link: `&larr; Soporte`
- Empty state con texto, no SVG
- Sin iconos decorativos — solo tipografía, color y layout

## 8. Archivos a crear/modificar

### Crear
1. `appPH/models/Ticket.py`
2. `appPH/views/soporte.py`
3. Serializers en `appPH/serializers.py` (agregar al existente)
4. `templates/html/soporte.html`
5. `templates/html/admin/soporte.html`

### Modificar
1. `appPH/models/__init__.py` — import Ticket
2. `appPH/views/__init__.py` — exports
3. `ProyectoPH/urls.py` — rutas nuevas
4. `appPH/management/commands/seed_permisos.py` — 3 permisos
5. `templates/base.html` — link en nav
6. `templates/html/index.html` — card módulo
7. `templates/html/admin/dashboard.html` — KPI
8. `templates/html/admin/base-admin.html` — link sidebar

## 9. Orden de implementación

1. Modelo `Ticket` + migración
2. Serializers
3. Vistas (API + page views)
4. URLs
5. Seed permisos
6. Template usuario
7. Template admin
8. Integración nav, home, admin
9. Tests

## 10. Futuro (v2)

- Notificaciones in-app cuando el admin responde
- Notificaciones por email
- Historial de comentarios (múltiples respuestas por ticket)
- Asignación de tickets a diferentes admins
- SLA / tiempo de respuesta
