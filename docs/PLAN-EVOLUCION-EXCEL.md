# Plan de Evolución: Transición de Excel a Plataforma Web

Este documento detalla el análisis completo de las herramientas heredadas (Excel) de Pizza Hut, las ventajas del sistema web `ProyectoPH`, y la hoja de ruta para erradicar por completo el método antiguo.

**Objetivo:** Que ningún proceso operativo dependa de archivos Excel. ProyectoPH debe ser la fuente única de verdad para auditorías, carnets, empleados y gestión de tiendas.

---

## 1. Inventario de Herramientas Heredadas (Excel)

### 1.1 AUDITORIA ADMINISTRATIVA.xlsm (~875 KB)

Archivo con macros VBA y 14 hojas interconectadas:

| Hoja | Contenido | Columnas |
|------|-----------|----------|
| RESUMEN | Resultado global (% cumplimiento) por categoría de riesgo | 5 |
| EVALUACION | Formato completo: 1 fila por pregunta con cumplimiento, semáforo, comentarios, criticidad, tipo de punto, datos del auditor/gerente/tienda duplicados en cada fila | 23 |
| Datos | Catálogos (auditores, cargos, marcas, tiendas 1-99, cumplimientos, criticidades, filtros) | 13 |
| EVIDENCIA | Observación + foto pegada por cada punto evaluado | 4 |
| PA (Plan de Acción) | Por cada punto: acción correctiva, responsable, fecha implementación, medida disciplinaria (verbal/escrita/suspensión), revisión del GO/GR | 30 |
| OTROS_SUSTENTOS | Cuadre de caja (fondo asignado vs efectivo + compras + vales), detalle de remesas | 18 |
| Guía | Manual de referencia por cada punto de evaluación con política y fecha | 8 |
| DESCUENTOS GERENCIALES | Detalle de descuentos aplicados | - |
| ANULACIONES | Registro de anulaciones del sistema | - |
| ANOMALIAS | Incidencias reportadas | - |
| REAL VS TEORICO | Consumo teórico vs real de inventarios | - |
| INVT D | Inventario diario | - |

**Categorías de evaluación:**
- GF: Gestión de Fondos Fijos (5 preguntas GT + 1 GA)
- GI: Gestión de Control de Inventarios (5 preguntas)
- LVR: Liquidación de Ventas y Remesas (6 preguntas)
- V: Ventas (5 preguntas)
- GT: Gestión de Tesorería
- GM: Gestión según Municipalidades

**Scoring:** `resultado = cumple / (cumple + no_cumple)`. Puntos "No Aplica" y "No Revisado" se excluyen.

**Datos duplicados:** Cada fila de EVALUACION repite: nombre auditor, fecha, nombre gerente de área, nombre encargado, cargo, código negocio, número tienda, última visita GA, otros hallazgos — 8 columnas idénticas en cada fila.

### 1.2 FORMATO TOLERANCIA CERO2.xlsm (~3.2 MB)

Estructura idéntica al administrativo pero con 10 hojas y categorías distintas:

| Hoja | Contenido |
|------|-----------|
| RESUMEN | Resultado global — regla: cualquier "No Cumple" = 0% |
| EVALUACION | Preguntas por categoría (23 cols) |
| Datos | Mismos catálogos |
| EVIDENCIA | Fotos pegadas |
| PA | Plan de Acción (30 cols) |
| OTROS_SUSTENTOS | Cuadre de caja |
| Check List Covid | Protocolo COVID |
| Check List Municipal | Checklist legal por municipalidad |
| Distritos de Lima | Catálogo geográfico |
| Provincias | Catálogo geográfico |

**Categorías de evaluación:**
- SA: Seguridad de Alimentos (productos vencidos, equipos, temperatura, químicos)
- CL: Carpeta Legal (checklist legal, carnets, documentos drivers, defensa civil)
- ST: Seguridad en Tiendas (mantenimiento, extintores)
- SST: Seguridad y Salud en el Trabajo (EPPs, zonas de riesgo, protocolo COVID)

**Peso:** 3.2 MB porque incluye imágenes embebidas en la hoja EVIDENCIA y hojas de catálogos geográficos.

### 1.3 Control de Carnet de Sanidad.xlsx (~74 KB)

3 hojas:

| Hoja | Filas | Contenido |
|------|-------|-----------|
| Resumen | 21 | Por tienda: total planilla, cantidad OK, POR VENCER, VENCIDO con % |
| Detallado | 130 | Por empleado: marca, tienda, nombre, DNI, cargo Micros, cargo iRest, número carnet, fecha expiración, estado |
| No Registrado | 5 | Empleados sin datos de carnet |

**Actualización manual:** Encabezado dice "Última Actualización: 29/12/2025". A fecha 07/04/2026, lleva 3+ meses desactualizado.

**Estados calculados visualmente:** OK, POR VENCER, VENCIDO — alguien los escribe o los calcula con fórmulas frágiles.

### 1.4 ControlAsistenciaDetalle.xlsx (~14 KB)

Export del sistema iRest con 27 columnas:

| Dato | Columnas |
|------|----------|
| Identificación | Situación (nombre), DNI, Cargo |
| Jornada | Días trabajados, Horas trabajadas |
| Extras | Horas extras 25%/35%, nocturnas 25%/35% |
| Otros | Feriados trabajados/compensados, tardanzas, descansos trabajados, horas nocturnas, horas adicionales |
| Despachos | T1-T4, Sin POD T1-T2, Total |

**Naturaleza:** Export puro de otro sistema. No se edita, solo se consulta.

---

## 2. Diagnóstico: Problemas del Método Excel

### 2.1 Problemas estructurales

| Problema | Impacto | Ejemplo real |
|----------|---------|-------------|
| **Fórmulas rotas** | Datos incorrectos sin que nadie lo note | Hoja PA del Excel Admin muestra `#REF!` en resultado y observación de preguntas de inventario |
| **Macros VBA frágiles** | Archivos que no abren o funcionan diferente en cada versión de Office | .xlsm requiere habilitar macros, versiones de 32/64 bits rompen compatibilidad |
| **Duplicación masiva de datos** | Inconsistencia, peso innecesario | Cada fila de EVALUACION repite 8 campos idénticos (auditor, fecha, tienda, etc.) |
| **Un archivo por tienda por auditoría** | 8 tiendas × 2 tipos × 12 meses = 192 archivos/año | Buscar "¿cómo le fue a PH-030 en Tolerancia Cero en marzo?" requiere abrir archivos uno por uno |
| **Sin control de versiones** | Se sobreescribe, se pierde el historial | El Excel actual de PH-079 muestra la auditoría del 27/12/2025 — las anteriores no existen |
| **Evidencia embebida** | Archivos de 3+ MB imposibles de enviar | Tolerancia Cero pesa 3.2 MB por las fotos pegadas en la hoja |
| **Actualización manual** | Datos desactualizados por meses | Carnets dice "29/12/2025" estando en abril 2026 |

### 2.2 Problemas operativos

| Problema | Impacto |
|----------|---------|
| **Flujo por email** | Auditor llena Excel → lo manda al GA → GA revisa → lo manda al GO → ida y vuelta de correos con adjuntos pesados |
| **Sin control de acceso** | Cualquiera con el archivo puede modificar cualquier dato. No hay registro de quién cambió qué |
| **Sin alertas** | Carnets por vencer, auditorías pendientes, planes de acción vencidos — nadie se entera hasta que es tarde |
| **Sin métricas agregadas** | "¿Cuál es el promedio de mis 8 tiendas este trimestre?" requiere abrir 8 archivos y calcular manualmente |
| **Plan de Acción muerto** | La hoja PA tiene 30 columnas pero nadie la llena ni la sigue. No hay mecanismo de seguimiento ni cierre |
| **Dependencia de una persona** | Solo el auditor o el GA sabe dónde está cada archivo y cómo llenarlo |

### 2.3 Riesgos de negocio

| Riesgo | Consecuencia |
|--------|-------------|
| **Manipulación de resultados** | Las fórmulas pueden editarse: un gerente puede cambiar un "No Cumple" a "Cumple" sin dejar rastro |
| **Incumplimiento municipal** | Carnets vencidos no detectados a tiempo = multas o cierre de tienda por la municipalidad |
| **Pérdida de información** | Un archivo corrupto o un disco formateado = auditorías perdidas sin backup |
| **Sin trazabilidad** | Auditoría interna o compliance no puede verificar quién evaluó qué, cuándo, ni qué evidencia se tomó |

---

## 3. Lo que ProyectoPH ya resuelve (Estado Actual)

### 3.1 Auditorías completas

| Funcionalidad Excel | Estado en ProyectoPH | Detalle |
|---------------------|---------------------|---------|
| Evaluación por categorías y preguntas | IMPLEMENTADO | `TipoAuditoria > Categoria > Pregunta > DetalleAuditoria` |
| Cumple / No Cumple / No Aplica | IMPLEMENTADO | `DetalleAuditoria.verificacion` (1=Cumple, 2=No Cumple, 3=No Aplica) |
| Cálculo automático de resultado | IMPLEMENTADO | `resultado = (cumple / total) * 100` en backend |
| Regla Tolerancia Cero | IMPLEMENTADO | Cualquier "No Cumple" → resultado = 0, sellado en backend (no manipulable) |
| Evidencia fotográfica por pregunta | IMPLEMENTADO | Modelo `Evidencia` → Cloudinary, compresión automática WebP, máx 1000px |
| Comentarios por pregunta | IMPLEMENTADO | `DetalleAuditoria.comentario` |
| PDF de resultado | IMPLEMENTADO | WeasyPrint con gráfico SVG de cumplimiento por categoría |
| Expiración automática (24h) | IMPLEMENTADO | `check_and_expire_audit()` — el Excel no tiene esto |
| Versionado de auditorías | IMPLEMENTADO | `Auditoria.version` — desactiva duplicados automáticamente |
| Validación de cierre | IMPLEMENTADO | `Auditoria.clean()` — no se puede finalizar sin evidencia donde se requiera |

### 3.2 Carnets de sanidad (SUPERIOR al Excel)

| Funcionalidad | Excel | ProyectoPH |
|---------------|-------|------------|
| Estado del carnet | Manual ("OK", "POR VENCER", "VENCIDO" escrito a mano) | Calculado automáticamente por fecha de vencimiento |
| Actualización | Manual — "Última actualización: 29/12/2025" | Tiempo real — cada carnet creado/editado actualiza el estado |
| Carga masiva | No existe | Import Excel (`CarnetImportExcelAPIView`) — detecta columnas, cruza DNI, crea/actualiza |
| OCR de foto | No existe | `CarnetScanPhotoAPIView` — Tesseract extrae DNI, código, fechas de la foto del carnet |
| Archivo de imagen | No existe | Foto del carnet se guarda en Cloudinary vinculada al registro |
| Vista por tienda | Hoja "Resumen" con % | Panel con filtros, estados por color, fechas de vencimiento |
| Empleados sin carnet | Hoja "No Registrado" (manual) | Detectados automáticamente al cruzar empleados activos vs carnets |

### 3.3 Gestión de empleados (NO EXISTE en Excel)

| Funcionalidad | ProyectoPH |
|---------------|------------|
| Registro de empleados por tienda | Modelo `Empleado` con DNI, nombre, cargo, tienda |
| Import masivo desde Excel | `EmpleadoImportExcelAPIView` — cruza con código de tienda, consulta RENIEC por DNI |
| Consulta RENIEC | `ConsultaDNIView` — auto-populate desde API de DNI de Perú |
| Jurisdicción automática | Cada rol ve solo los empleados de sus tiendas |

### 3.4 Gestión de tiendas (NO EXISTE en Excel)

| Funcionalidad | ProyectoPH |
|---------------|------------|
| Catálogo de tiendas | Modelo `Tienda` con código, dirección, distrito, geolocalización |
| Activar/desactivar tiendas | Sin eliminar datos históricos |
| Asociación gerente-tienda | `Tienda.idGerenteFK` → jerarquía automática |

### 3.5 Seguridad y control (IMPOSIBLE en Excel)

| Funcionalidad | ProyectoPH |
|---------------|------------|
| Roles y permisos granulares | 6 roles, 32 permisos, M2M configurable por admin |
| Data scoping por jerarquía | `get_tiendas_jurisdiccion()` — cada usuario ve solo lo que le corresponde |
| Protección anti-manipulación | Lógica de scoring en backend, no editable por usuario |
| Registro de acceso | `AccessLogMiddleware` — quién accedió qué, cuándo, desde dónde |
| Protección brute-force | `django-axes` — bloqueo tras 5 intentos fallidos |
| Auditoría de acciones | Signals de login/logout/failure con IP |
| Suspensión por falta de pago | Kill switch por Gerente de Área con cascada a subordinados |
| Modo demo | Presentación segura a clientes potenciales sin riesgo de modificación |

### 3.6 Checklist Municipal (parcialmente en Excel)

| Funcionalidad | Excel | ProyectoPH |
|---------------|-------|------------|
| Checklist legal | Hoja "Check List Municipal" dentro del Excel de Tolerancia Cero | Modelos `ChecklistItem > ChecklistRespuesta > EvidenciaChecklist` independientes |
| Por municipalidad | Filtro manual en Excel | Items vinculados a ítems específicos por checklist |

---

## 4. Lo que falta para erradicar Excel completamente

### 4.1 Plan de Acción post-auditoría (PRIORIDAD ALTA)

**Qué hace el Excel:** La hoja PA tiene 30 columnas por cada hallazgo "No Cumple":

```
PUNTO REVISADO → RESULTADO → OBSERVACION → CRITICIDAD
→ ACCION CORRECTIVA IMPLEMENTADA → RESPONSABLE → FECHA DE IMPLEMENTACION
→ ¿APLICA MEDIDA DISCIPLINARIA? (SI/NO)
→ TIPO DE MEDIDA (Verbal / Escrita / Suspensión / No Aplica)
→ DETALLE DE MEDIDA DISCIPLINARIA
→ REVISADO POR (Gerente de Operación / Regional)
→ PLANES TRANSVERSALES → MEDIDAS DISCIPLINARIAS ADICIONALES
```

**Por qué es crítico:** Sin Plan de Acción, la auditoría es solo un diagnóstico. El ciclo completo es: Evaluar → Identificar hallazgo → Asignar acción correctiva → Verificar corrección → Cerrar. El Excel tiene la estructura pero nadie la usa porque no hay seguimiento. El sistema web puede forzar el ciclo.

**Modelo propuesto:**
```
PlanAccion
├── idDetalleAuditoriaFK (el "No Cumple" que lo originó)
├── criticidad (leve / grave / muy_grave)
├── accionCorrectiva (texto)
├── responsable (FK a Usuario o texto libre)
├── fechaLimite (date)
├── fechaImplementacion (date, nullable)
├── evidenciaCorreccion (imagen, nullable)
├── aplicaMedidaDisciplinaria (bool)
├── tipoMedida (verbal / escrita / suspension / no_aplica)
├── detalleMedida (texto, nullable)
├── estado (pendiente / en_progreso / completado / vencido)
├── revisadoPor (FK a Usuario, nullable)
├── fechaRevision (date, nullable)
├── observacionRevisor (texto, nullable)
└── timestamps (creado, actualizado)
```

**Flujo:**
1. Al finalizar auditoría, el sistema genera automáticamente un PlanAccion por cada "No Cumple"
2. El Gerente de Tienda tiene X días para completar: acción correctiva + evidencia de corrección
3. El Gerente de Área revisa y cierra (o rechaza con observación)
4. Dashboard muestra planes vencidos, pendientes, completados

### 4.2 Dashboard gerencial consolidado (PRIORIDAD ALTA)

**Qué resuelve:** "¿Cómo van mis tiendas este trimestre?" — hoy requiere abrir N archivos Excel.

**Vistas propuestas:**
- Ranking de tiendas por nota promedio (últimos 30/60/90 días)
- Tendencia de notas por tienda (gráfico de línea)
- Distribución de hallazgos por categoría (¿dónde fallan más?)
- Planes de acción: pendientes vs completados vs vencidos
- Carnets: resumen por tienda (OK / por vencer / vencidos)
- Comparativo: auditoría actual vs anterior por tienda

**Accesible para:** Gerentes de Área, Gerentes Regionales, Administradores.

### 4.3 Exportación a Excel — IMPLEMENTADO ✓

**Implementado en:** `appPH/views/exportaciones.py` (2026-04-07)

**Estrategia "Excel Bridge":** El sistema no elimina Excel de la ecuación — lo convierte en un formato de entrada/salida. Los usuarios pueden importar sus datos desde Excel y exportar reportes al mismo formato que ya conocen, pero generados automáticamente desde datos en tiempo real.

**Exports implementados:**

| Endpoint | Qué genera | Hojas | Botón en |
|----------|------------|-------|----------|
| `GET /exportar/auditoria/<pk>/excel/` | Auditoría individual (equivale al .xlsm original) | RESUMEN + EVALUACION | Historial (por fila) |
| `GET /exportar/historial/excel/` | Listado de auditorías finalizadas (respeta filtros activos) | Historial Auditorías | Historial (toolbar) |
| `GET /exportar/carnets/excel/` | Control de carnets (equivale a `Control de Carnet de Sanidad.xlsx`) | Resumen + Detallado | Panel Carnets |
| `GET /exportar/empleados/excel/` | Empleados por tienda | Empleados | Gestión Empleados |

**Características:**
- Encabezados Pizza Hut red (`#D7000F`) con texto blanco
- Resultados coloreados: verde (≥80%), amarillo (50-79%), rojo (<50%)
- Estados de carnets coloreados: OK (verde), POR VENCER (amarillo), VENCIDO/NO REGISTRADO (rojo)
- Porcentajes con formato `0.00%`
- Anchos de columna auto-ajustados
- Respetan jurisdicción del usuario (`get_tiendas_jurisdiccion`)
- Formato del Excel de carnets replica la estructura exacta del `Control de Carnet de Sanidad.xlsx` legacy (Resumen por tienda + Detallado por empleado)

### 4.4 Criticidad de observaciones (PRIORIDAD MEDIA)

**Qué hace el Excel:** Campo CRITICIDAD con valores LEVE / GRAVE / MUY GRAVE por cada hallazgo.

**Implementación:** Agregar campo `criticidad` a `DetalleAuditoria` (choices: leve/grave/muy_grave, nullable — solo aplica cuando verificacion=2 "No Cumple"). Se usa en el Plan de Acción para priorizar.

### 4.5 Guía de evaluación integrada (PRIORIDAD BAJA)

**Qué hace el Excel:** Hoja "Guía" con la política de referencia y fecha de comunicación por cada punto de evaluación.

**Implementación:** Campo `guia` o `politicaReferencia` en el modelo `Pregunta`. El auditor puede consultarlo desde la app mientras evalúa, en lugar de buscar en otra hoja del Excel.

### 4.6 Cuadre de Caja y datos financieros (PRIORIDAD BAJA)

**Qué hace el Excel:** Hoja "OTROS_SUSTENTOS" con detalle de fondo fijo, efectivo, compras, vales, remesas.

**Decisión:** Estos datos son complementarios a la auditoría y provienen parcialmente de iRest. Evaluar si vale la pena replicarlos o si basta con que el auditor adjunte una foto del cuadre como evidencia. Por ahora, la evidencia fotográfica cubre la necesidad.

### 4.7 Integración de datos de asistencia (PRIORIDAD BAJA)

**Qué hace el Excel:** `ControlAsistenciaDetalle.xlsx` es un export de iRest con horas trabajadas, extras, tardanzas, despachos.

**Decisión:** No replicar iRest. Opción futura: importar el Excel de asistencia para cruzar datos (ej: "empleados con carnet vencido que están en turno activo" = riesgo legal inmediato). No es prioritario para la migración.

---

## 5. Propuesta de Valor (Resumen Ejecutivo)

### Para el Gerente de Tienda
> "En lugar de llenar un Excel de 14 hojas y mandarlo por correo, respondes la auditoría desde tu celular en 15 minutos. Las fotos se suben directo, los carnets se actualizan solos, y si tienes un hallazgo pendiente, te avisa antes de que venza."

### Para el Gerente de Área
> "En lugar de abrir 8 archivos para saber cómo van tus tiendas, entras al dashboard y ves el ranking, las tendencias y los planes de acción pendientes. Sabes quién cumplió y quién no, sin perseguir correos."

### Para Auditoría Interna
> "Los resultados son inmutables — nadie puede cambiar un 'No Cumple' después del hecho. Cada evaluación tiene timestamp, auditor, evidencia y versión. La trazabilidad es total."

### Para la Dirección
> "Una sola fuente de verdad para todas las tiendas. Datos en tiempo real, no archivos de hace 3 meses. Y si necesitan Excel para su reporte trimestral, lo exportan con un botón."

### Comparativa directa

| Aspecto | Excel (antes) | ProyectoPH (ahora) |
|---------|--------------|-------------------|
| Archivos por auditoría | 1 Excel de 3MB con macros | 0 archivos — todo en la nube |
| Tiempo para auditar | 30-45 min (llenar Excel + fotos + correo) | 10-15 min (desde celular) |
| Tiempo para consolidar resultados | Horas (abrir N archivos, calcular) | Instantáneo (dashboard) |
| Riesgo de manipulación | Alto (fórmulas editables) | Nulo (lógica en backend) |
| Historial | Se sobreescribe | Completo con versiones |
| Actualización de carnets | Manual, meses de retraso | Automática, tiempo real |
| Control de acceso | Ninguno (archivo compartido) | Roles + permisos + jurisdicción |
| Backup | Depende del disco local | Base de datos en la nube con backups |
| Acceso móvil | Difícil (Excel en celular) | Diseñado para móvil |
| Costo de licencias | Microsoft Office por usuario | Navegador web (gratis) |

---

## 6. Secuencia de Implementación

```
FASE 3 — Convivencia y confianza ✓ COMPLETADA (2026-04-07)
├── ✓ Exportación Excel de auditoría individual (RESUMEN + EVALUACION)
├── ✓ Exportación Excel de historial de auditorías (con filtros)
├── ✓ Exportación Excel de carnets (Resumen + Detallado, replica formato legacy)
└── ✓ Exportación Excel de empleados por tienda

FASE 1 — Cerrar el ciclo de auditoría (PRÓXIMA)
├── Plan de Acción (modelo + API + UI)
├── Criticidad de observaciones
└── Generación automática de planes desde "No Cumple"

FASE 2 — Visibilidad ejecutiva
├── Dashboard gerencial consolidado
├── Ranking de tiendas
└── Tendencias y comparativos

FASE 4 — Valor agregado (post-migración)
├── Guía de evaluación integrada en preguntas
├── Cruce asistencia × carnets (alertas de riesgo)
└── Notificaciones (email/push) para vencimientos
```

**Nota:** La Fase 3 se adelantó porque facilita la adopción — los usuarios pueden exportar sus datos al formato familiar de Excel en cualquier momento, lo que reduce la resistencia al cambio. La Fase 1 es el siguiente paso para cerrar el ciclo de auditoría.

---

*Última actualización: 2026-04-07*
*Basado en análisis directo de los archivos Excel de producción de Pizza Hut Perú.*
