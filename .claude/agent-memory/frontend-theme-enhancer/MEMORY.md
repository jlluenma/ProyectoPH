# Frontend Theme Enhancer - Project Memory

## Project Overview
Django web application: Pizza Hut Audit Management System
Working directory: `C:\Users\JORGE\Documents\PizzaHut\ProyectoPH`

## Framework & Architecture
- **Backend**: Django (Python)
- **Frontend**: Tailwind CSS via CDN (no build step)
- **Template system**: Django templates with `{% extends 'base.html' %}`
- **Dark mode mechanism**: Class-based (`dark` class on `<html>` element)
- **Theme persistence**: `localStorage.theme = 'dark'` / `'light'`

## Key Files
- `templates/base.html` — master template; contains Tailwind config, dark mode JS toggle, FOUC prevention script
- `templates/html/` — all page templates
- `templates/registration/` — password change templates
- `templates/html/partials/` — partial templates loaded via AJAX

## Dark Mode System (how it works)
- Tailwind config in `base.html`: `darkMode: 'class'`
- Toggle button in user dropdown menu (sun/moon icons) in `base.html`
- FOUC prevention: inline script at start of `<body>` applies `dark` class before first render
- Body base classes: `dark:bg-gray-900 dark:text-gray-100 transition-colors duration-200`

## Color Pattern Applied (Tailwind dark: classes)
| Element | Light | Dark |
|---|---|---|
| Page background | `bg-gray-100` | `dark:bg-gray-900` (base) |
| Card/surface | `bg-white` | `dark:bg-gray-800` |
| Secondary surface | `bg-gray-50` | `dark:bg-gray-700` |
| Primary border | `border-gray-200` | `dark:border-gray-700` |
| Secondary border | `border-gray-100` or `border-gray-300` | `dark:border-gray-600` |
| Primary text | `text-gray-900` | `dark:text-gray-100` |
| Secondary text | `text-gray-700` or `text-gray-600` | `dark:text-gray-300` |
| Muted text | `text-gray-500` | `dark:text-gray-400` |
| Very muted | `text-gray-400` | `dark:text-gray-500` |
| Dividers | `divide-gray-200` | `dark:divide-gray-700` |
| Form inputs | `border-gray-300 bg-white text-gray-900` | `dark:border-gray-600 dark:bg-gray-700 dark:text-gray-100` |
| Danger area bg | `bg-red-50` | `dark:bg-red-900/20` |
| Success area bg | `bg-green-50` | `dark:bg-green-900/40` |
| Blue badge | `bg-blue-100 text-blue-800` | `dark:bg-blue-900/40 dark:text-blue-300` |

## Files Status (Dark Mode)
All files in `templates/` have been updated to support dark mode:
- `templates/base.html` — complete (theme system lives here; footer dark classes fixed 2026-02-17)
- `templates/html/signin.html` — complete
- `templates/html/signup.html` — complete
- `templates/html/index.html` — complete
- `templates/html/lobby.html` — was already complete
- `templates/html/panel-auditorias.html` — complete
- `templates/html/auditoria.html` — complete (including radio button peer-checked dark variants)
- `templates/html/historial-auditorias.html` — complete
- `templates/html/panel-aprobacion.html` — complete
- `templates/html/gestion_tiendas.html` — complete
- `templates/html/gestion_empleados.html` — complete
- `templates/html/panel-carnets.html` — complete (both modals updated)
- `templates/html/usuario_editar.html` — complete (JS class injection updated for dark)
- `templates/html/detalle-auditoria.html` — placeholder only, no content yet
- `templates/html/reporte_auditoria.html` — PDF generation template, hardcoded CSS, NO dark mode (correct)
- `templates/html/reporte_carnets_pdf.html` — PDF generation template, hardcoded CSS, NO dark mode (correct)
- `templates/html/partials/auditoria_rows.html` — complete
- `templates/registration/password_change_form.html` — complete (JS class injection updated for dark)
- `templates/registration/password_change_done.html` — complete

## Known Issues Fixed
- **Dropdown dark mode gap (2026-02-17)**: `div#userMenu` in `base.html` had `bg-white` but no `dark:` variants on the container or its child elements. Fixed by adding `dark:bg-gray-800 dark:ring-gray-700` to the container and `dark:text-gray-200 dark:hover:bg-gray-700` to all menu items. The `darkModeToggle` button already had its dark classes — the missing ones were on the surrounding dropdown shell and sibling items.

## Special Patterns
- **Django form rendering**: Files using `{{ form.field }}` render inputs dynamically. Dark mode applied via inline `<script>` tags that inject classList, or via Tailwind arbitrary selector syntax (`dark:[&_input]:bg-gray-700`) where possible.
- **PDF templates** (`reporte_auditoria.html`, `reporte_carnets_pdf.html`): These are rendered server-side for PDF generation. They use hardcoded CSS, not Tailwind. Dark mode should NOT be applied.
- **Radio button peer-checked pattern** (in `auditoria.html`): Use `peer-checked:` combined with `dark:peer-checked:` variants for custom radio UI.
- **Colored semantic areas**: Use opacity modifiers for colored dark surfaces (`dark:bg-red-900/20`, `dark:bg-green-900/40`) to preserve semantic color while adapting to dark backgrounds.

## Brand Color
- `pizza-red` = `#D7000F` (custom Tailwind color defined in base.html config)
- `pizza-dark` = custom dark color used in some headings
