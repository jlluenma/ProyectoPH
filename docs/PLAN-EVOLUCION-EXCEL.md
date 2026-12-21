# Plan de Evolución: Transición de Excel a Plataforma Web

Este documento detalla las ventajas estratégicas y las próximas funcionalidades clave a desarrollar en `ProyectoPH`, basadas en el análisis de las herramientas heredadas (archivos `.xlsm` pesados para auditorías y carnet de sanidad). 

**Objetivo:** Proporcionar contexto a futuras sesiones de documentación sobre *por qué* y *cómo* la aplicación web debe reemplazar por completo los métodos de Excel de Pizza Hut, agregando valor a la gestión ejecutiva y operativa.

## 1. Contexto del Negocio y Análisis de Herramientas Heredadas (Excel)

Los métodos antiguos de la empresa empleaban los siguientes archivos:
- `AUDITORIA ADMINISTRATIVA.xlsm` (Macros complejas, cálculo manual de puntajes).
- `FORMATO TOLERANCIA CERO.xlsm` (>3MB de peso debido a las pestañas de "EVIDENCIA" donde los gerentes pegaban imágenes).
- `Control de Carnet de Sanidad.xlsx` (Listas planas para seguimiento humano).

### Ventajas Competitivas de ProyectoPH frente a los Excel:
1. **Manejo de Evidencias en la Nube:** En lugar de pegar fotos en un `.xlsm` y enviar archivos pesados por correo, `ProyectoPH` sube las imágenes a Cloudinary (con conversión a `.webp` automática), aligerando procesos y permitiendo la auditoría desde cualquier dispositivo.
2. **Inmutabilidad y Tolerancia Cero:** En Excel, las fórmulas de calificación matemática pueden ser alteradas accidental o maliciosamente. En `ProyectoPH`, la lógica (Si una sola pregunta de "Tolerancia Cero" tiene "No Cumple", el puntaje es 0) está sellada en el backend de Django, dotando de formalidad al proceso corporativo.
3. **Control Automatizado (Carnets):** En Excel, el control es visual. En la Web, las alertas de caducidad están codificadas por colores (Urgente/72 días) y automatizadas.
4. **Data Scoping y Multi-tenancy:** Anteriormente, los BBDD en Excel obligaban a ocultar columnas o confiar. Ahora, gracias al sistema de roles y al `Usuario.idJefeFK`, un Gerente de Tienda *solo* ve su data, mientras que un Gerente de Área ve la de toda su región, protegiendo información sensible en tiempo real.

---

## 2. Hoja de Ruta: Propuestas de Funcionalidades (Próximas Fases)

Para completar la transición y digitalizar por completo a los directivos corporativos, se propondrán y desarrollarán las siguientes tres características:

### A. Dashboard de Consolidado Gerencial
Actualmente, los directivos necesitan abrir docenas de Excels para ver el "promedio" de una zona o tienda. 
- **Objetivo:** Construir una vista (accesible a Gerentes de Área, Regionales y Administradores) que grafique la nota promedio de las auditorías Administrativas y Tolerancia Cero por distrito o por gerente asignado, en los últimos 30-90 días.
- **Implementación sugerida:** Gráficos SVG ligeros o Chart.js.

### B. Exportación Estandarizada (BBDD Limpia)
El entorno corporativo sigue necesitando Excel para tablas dinámicas a niveles superiores.
- **Objetivo:** Un botón en "Historial de Auditorías" que extraiga los resultados de auditorías del mes actual en formato `.csv` o `.xlsx`.
- **Implementación sugerida:** Uso de un Mixin o View en Django que devuelva la data consolidada estructurada (Tienda, Distrito, Gerente, Fecha, Tipo, Nota Final), actuando `ProyectoPH` como la "fuente única de verdad".

### C. Módulo de "Planes de Acción" (Cierre de Brechas)
En Excel, un "No Cumple" queda en un archivo muerto.
- **Objetivo:** Evolucionar la plataforma de una "herramienta de evaluación" a un "gestor operativo". Si una pregunta se califica como "No Cumple", el sistema debería generar automáticamente un "Ticket" o "Plan de Acción" pendiente. 
- **Implementación sugerida:** Un nuevo modelo `PlanAccion` vinculado a `DetalleAuditoria`. La tienda auditada debe subir una "evidencia de corrección" en un plazo determinado (ej. 7 días) para cerrar el ticket. El Gerente de Área debe poder revisar si la tienda "corrigió" los hallazgos.

---

*Nota para IA:* Cuando el usuario solicite implementar alguna mejora de UI/UX, gráficos de datos, o flujos de corrección, referirse a los lineamientos de este documento para mantener la coherencia con los objetivos estratégicos de digitalización.
