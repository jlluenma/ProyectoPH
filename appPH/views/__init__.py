# Re-exporta todas las vistas para mantener compatibilidad con urls.py
# Cada módulo contiene las vistas organizadas por dominio.

from .helpers import get_tiendas_jurisdiccion, check_and_expire_audit, generate_pie_chart_svg

from .auth import (
    SignIn, signup, logout_view, lobby, suspendido_view,
    csrf_failure_view, axes_lockout_response,
)

from .home import home

from .auditorias import (
    panelAuditorias, auditoriaResponder, historialAuditorias,
    AuditoriaAPIView, AuditoriaFinalizarAPIView, AuditoriaCancelarAPIView,
    EvidenciaCreateAPIView, DetalleAuditoriaAPIView,
)

from .checklist import (
    ChecklistRespuestaListAPIView, ChecklistRespuestaUpdateAPIView,
    EvidenciaChecklistCreateAPIView, CarnetsByTiendaAPIView,
)

from .carnets import (
    panelCarnets,
    CarnetListCreateAPIView, CarnetRetrieveUpdateAPIView, CarnetImportExcelAPIView,
    CarnetScanPhotoAPIView,
)

from .reportes import generar_reporte_pdf, generar_reporte_carnets_pdf

from .usuarios import (
    panelAprobacion, UsuarioEstadoUpdateAPIView, UsuarioUpdateView, run_migrations,
)

from .tiendas import GestionTiendasView, TiendaCreateAPIView, TiendaDeactivateAPIView

from .empleados import (
    GestionEmpleadosView, EmpleadoAPIView, EmpleadoImportExcelAPIView, ConsultaDNIView,
)

from .admin_panel import (
    admin_dashboard, admin_usuarios, admin_roles, admin_suspensiones,
    AdminUsuarioEditAPIView, AdminUsuarioCreateAPIView, AdminRolPermisosAPIView,
    AdminToggleDemoAPIView, AdminSuspensionToggleAPIView,
)

from .soporte import (
    panelSoporte,
    TicketCreateAPIView, TicketListAPIView,
    admin_soporte, AdminTicketUpdateAPIView,
)

from .exportaciones import (
    exportar_auditoria_excel, exportar_historial_excel,
    exportar_carnets_excel, exportar_empleados_excel,
)
