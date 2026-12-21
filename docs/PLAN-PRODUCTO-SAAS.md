# Plan: de ProyectoPH a plataforma SaaS multiempresa

> Estado: propuesta (2026-11-11). Nombre del producto: por decidir.
> Base: rumbo definido por Jorge el 2026-10-19 y el 2026-10-29. Una sola instalación y una sola base de datos para todas las empresas, cobro por suscripción y auditorías como uno de varios módulos.

---

## 1. Qué es el producto

**Una frase:** sistema de control operativo para cadenas con sucursales: auditorías con evidencia, documentos del personal con vencimiento y cumplimiento municipal, con una vista por jerarquía (tienda → área → región → dirección).

**Cliente ideal (v1):** cadenas y franquiciados en Perú con 5 a 200 sucursales (restaurantes, retail, farmacias, cafeterías) que hoy controlan todo con Excel y WhatsApp. Pizza Hut es el caso probado y será la empresa #1 de la plataforma.

**Por qué paga:**
1. El supervisor de área ve el estado de todas sus tiendas sin pedir archivos.
2. Las evidencias son fotos con fecha que no se pueden alterar, no capturas pegadas en un `.xlsm`.
3. Avisa antes de que venzan los carnets de sanidad y los documentos municipales, que en una inspección se traducen en multas.
4. Cada "No cumple" genera una tarea con plazo (planes de acción) y no queda olvidado en un archivo.

### Módulos

| Módulo | Contenido | Estado hoy |
|---|---|---|
| **Núcleo** | Empresas, marcas, sucursales, personal, usuarios, roles/permisos, jerarquía | Existe, pero pensado para una sola empresa |
| **Auditorías** | Plantillas, ejecución móvil, evidencia, puntaje, PDF, historial | Existe; las plantillas son globales y se editan en el Django admin |
| **Documentos del personal** | Carnets de sanidad (hoy) → cualquier documento con vencimiento, importación Excel, OCR | Existe solo para carnets |
| **Cumplimiento municipal** | Checklist de licencias/certificados con fechas de validez | Existe como checklist global fijo |
| **Planes de acción** | Tarea por cada hallazgo, plazo, evidencia de corrección, aprobación del superior | Propuesto en `PLAN-EVOLUCION-EXCEL.md` |
| **Analítica** | Dashboard consolidado por zona/gerente, exportación Excel | Propuesto |
| **Soporte** | Tickets del cliente al proveedor | Existe |

Los módulos se activan por plan de suscripción (sección 5).

---

## 2. Diagnóstico: qué sirve y qué ata el código a Pizza Hut

### Lo que se reutiliza tal cual
- Flujo de auditoría (versionado, expiración a 24 h, evidencia obligatoria, PDF con WeasyPrint).
- Compresión WebP, Cloudinary, importación Excel endurecida y OCR.
- Sistema de permisos granular (`tiene_permiso`) y panel admin.
- Middlewares de suspensión y demo, y la seguridad (axes, throttling, validación de archivos).
- Imagen Docker lista para Railway y Cloud Run.

### Lo que impide tener una segunda empresa
| Problema | Dónde | Consecuencia con 2 empresas |
|---|---|---|
| No existe la entidad "empresa cliente" | modelos | No hay forma de separar los datos de un cliente de los de otro |
| Unicidad global | `Tienda.codigoTienda`, `Empleado.dni`, `Usuario.nombreUsuario`, `Rol.nombreRol`, `TipoAuditoria.nombreTipo`, `Categoria.nombreCategoria` | Dos clientes no pueden tener la tienda "001" ni el mismo empleado (alguien que trabaja en dos cadenas) |
| Jurisdicción y permisos por nombre de rol | ~70 referencias a `rol_lower`/`nombreRol`, `ROLES_GERENCIALES`, `Tienda.clean()` | Un cliente que llame a sus roles "Supervisor zonal" rompe la lógica |
| "Tolerancia Cero" por nombre | `views/auditorias.py:316`, `views/reportes.py:52` | La regla de puntaje depende de un string |
| Plantillas de auditoría y checklist globales | `TipoAuditoria`, `Categoria`, `Pregunta`, `ChecklistItem` | Todos los clientes verían los cuestionarios de Pizza Hut |
| Branding fijo | `pizza-red` en 23 templates; 148 referencias en total | Cada cliente vería la marca de otro |
| Suspensión por Gerente de Área | `panel-admin/suspensiones` | Es un parche de cobro; en SaaS el que paga es la empresa |
| Cero tests | `appPH/tests.py` (3 líneas) | Agregar el filtro por empresa a cada consulta sin tests es la forma más fácil de filtrar datos entre clientes |

Además hay que verificar `Auditoria.calcular_resultado_final()`: cuenta `verificacion=True` (=1, Cumple) sobre el total de preguntas, **incluidas las "No aplica"**, lo que baja el puntaje. También calcula el resultado dos veces dentro de `save()`. Hay que confirmar la regla con Pizza Hut antes de fijarla en tests.

### Lo que es específico de Perú (no es un problema, pero conviene aislarlo)
DNI/RENIEC (apiperu.dev), carnet de sanidad, ubigeo y checklist municipal. Se agrupan como "localización Perú": el núcleo no depende de ellos y quedan listos si algún día se vende fuera.

---

## 3. Arquitectura multiempresa

### 3.1 Modelo de datos

```
Empresa (tenant: el que paga)
 ├── Suscripcion → Plan
 ├── Marca (1..n: un franquiciado puede operar varias marcas)
 │    └── Tienda/Sucursal
 ├── Empleado
 ├── Usuario  (pertenece a 1 empresa en v1)
 ├── Rol (roles propios de la empresa, creados desde una plantilla)
 └── Plantillas: TipoAuditoria > Categoria > Pregunta, ChecklistItem
```

- **Nuevo modelo `Empresa`:** `nombre`, `ruc`, `slug`, `estado`, `fechaCreacion`, branding por defecto. `Marca` pasa a colgar de `Empresa` (`idEmpresaFK`).
- **Clase base abstracta `ModeloEmpresa`** con `idEmpresaFK` y un manager con alcance de empresa. La heredan todas las tablas de negocio, incluidas Auditoria, DetalleAuditoria, Evidencia, Carnet y Ticket. Las tablas hijas también llevan la FK, aunque sea redundante, para poder filtrar directo y aplicar RLS después.
- **Unicidad por empresa:** `UniqueConstraint(fields=['idEmpresaFK', 'codigoTienda'])`, igual para DNI, nombre de rol, nombre de tipo, etc. El login pasa a ser por **email** (único global) o por `usuario@slug-empresa`.
- **`Permiso` sigue siendo global** (es el catálogo de lo que el software sabe hacer). Los `Rol` son por empresa.

### 3.2 Cómo se garantiza el aislamiento (tres capas)

1. **Contexto de empresa por request:** un middleware lee la empresa del usuario autenticado y la guarda en un `contextvars.ContextVar`. `ModeloEmpresa.objects` filtra automáticamente por esa empresa; `Modelo.todas_las_empresas` existe solo para la consola de plataforma y los comandos de gestión.
2. **Validación en escritura:** `ModeloEmpresa.save()` asigna la empresa del contexto y rechaza FKs que apunten a otra empresa (p. ej. una auditoría de la empresa A sobre una tienda de la empresa B).
3. **Row Level Security de PostgreSQL (fase 5):** políticas `USING (empresa_id = current_setting('app.empresa_id')::int)` como defensa en profundidad, para que un bug en una vista no pueda filtrar datos.

`get_tiendas_jurisdiccion()` sigue funcionando igual, pero siempre dentro de la empresa: la jerarquía resuelve **qué ve cada quién dentro de su empresa** y el tenant resuelve **qué empresa ve**.

**Descartado:** un esquema de Postgres por empresa (`django-tenants`). Aísla mejor, pero complica las migraciones, la analítica de plataforma y el despliegue en Railway, y no hace falta con decenas de clientes. Se puede reconsiderar si llega un cliente corporativo que lo exija por contrato.

### 3.3 Resolución de la empresa
- **v1:** la empresa sale del usuario que inicia sesión. Hay un solo dominio y no hace falta DNS por cliente.
- **Después (opcional):** subdominio `slug.producto.pe` para login con marca propia. Solo cambia el middleware.

### 3.4 Roles sin nombres en el código
Los checks de jurisdicción dejan de comparar nombres. `Rol` gana dos campos:
- `alcance`: `empresa` (ve todo) / `subordinados` (jerarquía por `idJefeFK`) / `sucursal` (solo su tienda).
- `nivel`: entero para ordenar la jerarquía y validar quién puede ser jefe de quién.

`get_tiendas_jurisdiccion()` decide por `alcance`. Al crear una empresa se clonan los roles de una **plantilla de roles** (los 5 actuales), que el cliente puede renombrar. `ROLES_GERENCIALES` y las listas en `Tienda.clean()` desaparecen.

### 3.5 Dos tipos de administrador
- **Administrador de empresa:** el rol actual "administrador", limitado a su empresa.
- **Operador de plataforma (Jorge):** `User.is_staff` más una consola propia (`/plataforma/`) para ver empresas, suscripciones, uso, tickets y entrar en modo soporte a una empresa (con registro de auditoría). Nunca se mezcla con los roles de cliente.

---

## 4. Desacople de Pizza Hut

| Hoy | Mañana |
|---|---|
| `nombreTipo == "TOLERANCIA CERO"` | `TipoAuditoria.modoPuntaje`: `porcentaje` / `tolerancia_cero` (campo elegible) |
| Preguntas editadas en Django admin | **Editor de plantillas** en la app: tipos, categorías, preguntas, orden, evidencia obligatoria y duplicado de plantillas. Sin esto no se puede incorporar un segundo cliente |
| Plantillas globales | Cada empresa tiene las suyas; la plataforma ofrece **plantillas base** por rubro (restaurante, retail) para copiar al crear la empresa |
| `ChecklistItem` global | Plantilla por empresa, con la versión Perú/municipal como base |
| `Carnet` (1 a 1 con empleado) | `TipoDocumento` (carnet de sanidad, certificado, capacitación…) + `DocumentoEmpleado` con vencimiento; el carnet es el primer tipo. Se migra sin perder datos |
| `pizza-red`, logo fijo | Variables CSS (`--color-marca`) generadas desde `Marca.color_primario`/`logo` (los campos ya existen). Tailwind usa `bg-[var(--color-marca)]` |
| Mapeo de cargos fijo en importaciones | Tabla de cargos por empresa, con su mapeo al importar desde Excel |
| `ProyectoPH`, `appPH` | Renombrar el paquete de configuración cuando haya nombre. **Mantener `label = 'appPH'`** en el `AppConfig` para no reescribir 43 migraciones ni las tablas; los módulos nuevos van en apps nuevas (`plataforma`, `planes_accion`) |

---

## 5. Suscripción y cobro

### Modelos
- `Plan`: nombre, precio por sucursal/mes, módulos incluidos (M2M a `Modulo`), límites (`maxSucursales`, `maxUsuarios`, almacenamiento).
- `Suscripcion`: empresa, plan, `estado` (`prueba` / `activa` / `vencida` / `suspendida` / `cancelada`), `inicioPeriodo`, `finPeriodo`, `diasGracia`.
- `Pago`: registro manual o por pasarela.

### Comportamiento
- **Prueba de 14 días** con todos los módulos.
- **Vencida:** se puede iniciar sesión y leer, pero no escribir (reutiliza la lógica de `DemoMiddleware`) y se muestra un banner de pago.
- **Suspendida:** sin acceso (reutiliza `SuspensionMiddleware`, pero a nivel empresa).
- La **suspensión por Gerente de Área se reemplaza** por el estado de la suscripción. Se puede conservar la suspensión individual de usuarios como herramienta del cliente, sin relación con el cobro.
- Decorador/permiso `@requiere_modulo('planes_accion')` para ocultar y bloquear lo que el plan no incluye.

### Pasarela
Con 0 a 10 clientes, conviene **facturación manual** (transferencia o Yape empresarial más factura electrónica) y marcar el pago desde la consola de plataforma. Se automatiza (Culqi o Mercado Pago, cobro recurrente) cuando el trabajo manual cueste más que la integración. El modelo `Pago` ya queda preparado.

### Precio (estructura, montos por definir)
Por sucursal activa al mes, con un mínimo mensual. Dos o tres planes: *Esencial* (núcleo + auditorías), *Operación* (+ documentos, municipal, planes de acción) y *Corporativo* (+ analítica, exportaciones, soporte prioritario).

---

## 6. Alta de un cliente nuevo (onboarding)

1. Registro público: empresa (nombre, RUC), administrador (email, contraseña) y rubro → crea `Empresa`, `Suscripcion(prueba)`, roles de plantilla y plantillas de auditoría del rubro.
2. Asistente inicial: logo y color → sucursales (formulario o Excel) → personal (Excel, con la importación actual generalizada) → invitar gerentes por email.
3. Invitaciones por enlace con token que sustituyen el signup con validación por DNI contra `Empleado`. El registro libre con aprobación queda como opción por empresa.
4. La empresa demo (datos ficticios) reemplaza al usuario `demo` actual: cada prospecto recibe un acceso de solo lectura a una empresa de ejemplo, no a los datos de Pizza Hut.

---

## 7. Fases

Cada fase deja producción funcionando para Pizza Hut. Ninguna se mezcla con la siguiente en el mismo PR.

### Fase 0: Red de seguridad (antes de tocar el modelo)
- Tests de: `get_tiendas_jurisdiccion` (cada rol, tiendas huérfanas), puntaje (normal, tolerancia cero, "No aplica"), expiración, cierre con evidencia, permisos de cada API y middlewares de suspensión/demo.
- Corregir lo que salga (doble cálculo en `Auditoria.save()`, regla de "No aplica").
- CI en GitHub Actions: `manage.py check` + tests en Postgres.
- **Termina cuando:** hay tests de cada endpoint protegido y corren en CI.

### Fase 1: Empresa como tenant
- Modelo `Empresa`, `ModeloEmpresa`, manager con alcance, middleware de contexto.
- Migración en tres pasos: (a) FK nullable, (b) migración de datos que crea la empresa "Pizza Hut" y la asigna a todas las filas, (c) FK obligatoria y unicidad por empresa.
- Login por email.
- **Tests de aislamiento:** con dos empresas sembradas, recorrer cada endpoint con un usuario de A y verificar que nunca ve ni modifica datos de B.
- **Termina cuando:** se puede crear una segunda empresa por shell y los tests de aislamiento pasan.

### Fase 2: Producto genérico
- Roles por `alcance`/`nivel` y eliminación de las comparaciones por nombre de rol.
- `modoPuntaje`, editor de plantillas de auditoría y checklist por empresa.
- Branding por empresa/marca con variables CSS y limpieza de `pizza-red`.
- `TipoDocumento` + `DocumentoEmpleado` (migrando los carnets).
- Renombre del producto (si ya hay nombre).
- **Termina cuando:** una empresa ficticia de otro rubro funciona de punta a punta sin ver nada de Pizza Hut.

### Fase 3: Plataforma SaaS
- `Plan`, `Suscripcion`, `Pago`, `Modulo` y `@requiere_modulo`.
- Consola `/plataforma/` para el operador.
- Registro público, asistente inicial, invitaciones por email (requiere proveedor de correo transaccional) y empresa demo.
- Retirar la suspensión por Gerente de Área.
- Landing pública con precios.
- **Termina cuando:** un prospecto se registra solo, usa la prueba, y Jorge lo activa o suspende desde la consola.

### Fase 4: Módulos de valor (lo que diferencia al producto)
- Planes de acción (cada "No cumple" genera una tarea con plazo y evidencia de corrección que aprueba el superior).
- Dashboard consolidado por zona/gerente/periodo.
- Exportación a Excel del historial.
- Alertas por email de vencimientos y planes atrasados (tarea programada, p. ej. Cloud Scheduler o cron de Railway que ejecute un `manage.py`).
- PWA (instalable, captura de fotos más fluida) en lugar de una app nativa.

### Fase 5: Endurecimiento para clientes grandes
- RLS en PostgreSQL.
- Bitácora de auditoría (quién cambió qué) por empresa.
- Exportación completa de los datos de una empresa (portabilidad y baja).
- Backups probados con restauración.
- Cumplimiento de la **Ley 29733** (datos personales): se tratan DNI, nombres y fotos de empleados de terceros. Se necesitan contrato de encargo de tratamiento con cada cliente, política de privacidad, registro del banco de datos ante la ANPD y retención/borrado definidos.

---

## 8. Decisiones abiertas (para Jorge)

1. **Nombre del producto** (bloquea el renombre de la fase 2 y la landing, pero no las fases 0 y 1).
2. **Rubro inicial:** solo restaurantes (mensaje más claro, plantillas más afinadas) o cadenas en general.
3. **¿Un usuario puede pertenecer a varias empresas?** (p. ej. un consultor externo). En v1 se propone que no; si se necesita, se agrega una tabla `Membresia` sin rehacer el tenant.
4. **Situación con Pizza Hut:** ¿pasará a pagar la suscripción, tendrá precio de cliente fundador o seguirá como piloto? Define si la fase 3 tiene urgencia.
5. **Precio por sucursal** y planes concretos.
6. **Correo transaccional** (Resend, SES, Brevo), necesario desde la fase 3.

## 9. Fuera de alcance de la v1
App móvil nativa, SSO/SAML, API pública para terceros, varios países/monedas, facturación electrónica integrada (se emite por fuera) y personalización por cliente que no se pueda configurar desde la app (nada de forks por cliente).
