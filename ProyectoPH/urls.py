"""
URL configuration for ProyectoPH project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path
from appPH.views import SignIn, home, signup, lobby
from appPH.views import (
    AuditoriaAPIView, AuditoriaFinalizarAPIView, EvidenciaCreateAPIView,
    DetalleAuditoriaAPIView, AuditoriaCancelarAPIView, UsuarioEstadoUpdateAPIView,
    CarnetListCreateAPIView, CarnetRetrieveUpdateAPIView, CarnetImportExcelAPIView, CarnetScanPhotoAPIView,
    EmpleadoImportExcelAPIView,
    ChecklistRespuestaListAPIView, ChecklistRespuestaUpdateAPIView,
    EvidenciaChecklistCreateAPIView, CarnetsByTiendaAPIView,
    AdminUsuarioEditAPIView, AdminUsuarioCreateAPIView, AdminRolPermisosAPIView,
    AdminToggleDemoAPIView, AdminSuspensionToggleAPIView,
    TicketCreateAPIView, TicketListAPIView, AdminTicketUpdateAPIView)
from appPH import views
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.auth import views as auth_views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', views.SignIn, name='signin'),
    path('signup/', views.signup, name='signup'),
    path('home/', views.home, name='home'),
    path('lobby/', views.lobby, name='lobby'),
    path('logout/', views.logout_view, name='logout'),
    path('panel-auditorias/', views.panelAuditorias, name='panelauditorias'),
    path('auditoria/<int:pk>/responder/', views.auditoriaResponder, name='auditoria_responder'),
    path('api/auditorias/', AuditoriaAPIView.as_view(), name='auditoria-list-create'),
    path('api/auditorias/<int:pk>/finalizar/', AuditoriaFinalizarAPIView.as_view(), name='auditoria-finalizar'),
    path('api/detalles/<int:pk>/', DetalleAuditoriaAPIView.as_view(), name='detalle-auditoria-update'),
    path('api/evidencias/', EvidenciaCreateAPIView.as_view(), name='evidencia-create'),
    path('historial-auditorias/', views.historialAuditorias, name='historial_auditorias'),
    path('reporte-auditoria/<int:pk>/', views.generar_reporte_pdf, name='generar_reporte_pdf'),
    path('api/auditorias/<int:pk>/cancelar/', AuditoriaCancelarAPIView.as_view(), name='auditoria-cancelar'),
    path('perfil/password/', 
         auth_views.PasswordChangeView.as_view(template_name='registration/password_change_form.html'), 
         name='password_change'),
         
    path('perfil/password/done/', 
         auth_views.PasswordChangeDoneView.as_view(template_name='registration/password_change_done.html'), 
         name='password_change_done'),
    path('perfil/editar/', views.UsuarioUpdateView.as_view(), name='user_edit'),
    path('panel-aprobacion/', views.panelAprobacion, name='panel_aprobacion'),
    path('api/usuarios/<int:pk>/', UsuarioEstadoUpdateAPIView.as_view(), name='usuario-estado-update'),
    path('panel-carnets/', views.panelCarnets, name='panel_carnets'),
    path('api/carnets/', CarnetListCreateAPIView.as_view(), name='carnet-list-create'),
    path('api/carnets/<int:pk>/', CarnetRetrieveUpdateAPIView.as_view(), name='carnet-retrieve-update'),
    path('api/carnets/import-excel/', CarnetImportExcelAPIView.as_view(), name='carnet-import-excel'),
    path('api/carnets/scan-photo/', CarnetScanPhotoAPIView.as_view(), name='carnet-scan-photo'),
    path('api/admin/run-migrations/', views.run_migrations, name='run_migrations'),
    path('gestion-tiendas/', views.GestionTiendasView.as_view(), name='gestion_tiendas'),
    path('gestion-tiendas/<int:tienda_id>/empleados/', views.GestionEmpleadosView.as_view(), name='gestion_empleados'),
    path('api/empleados/save/', views.EmpleadoAPIView.as_view(), name='empleado_api'),
    path('api/empleados/import-excel/', EmpleadoImportExcelAPIView.as_view(), name='empleado-import-excel'),
    path('api/tiendas/create/', views.TiendaCreateAPIView.as_view(), name='tienda_create_api'),
    path('api/tiendas/<int:pk>/deactivate/', views.TiendaDeactivateAPIView.as_view(), name='tienda_deactivate_api'),
    path('reporte-carnets-pdf/', views.generar_reporte_carnets_pdf, name='reporte_carnets_pdf'),
    path('api/consulta-dni/', views.ConsultaDNIView.as_view(), name='consulta_dni_api'),
    # Checklist Municipal
    path('api/checklist/<int:detalle_pk>/', ChecklistRespuestaListAPIView.as_view(), name='checklist-respuesta-list'),
    path('api/checklist/respuesta/<int:pk>/', ChecklistRespuestaUpdateAPIView.as_view(), name='checklist-respuesta-update'),
    path('api/checklist/evidencia/', EvidenciaChecklistCreateAPIView.as_view(), name='checklist-evidencia-create'),
    path('api/carnets/tienda/<int:tienda_pk>/', CarnetsByTiendaAPIView.as_view(), name='carnets-by-tienda'),
    # Panel Admin
    path('panel-admin/', views.admin_dashboard, name='admin_dashboard'),
    path('panel-admin/usuarios/', views.admin_usuarios, name='admin_usuarios'),
    path('panel-admin/roles/', views.admin_roles, name='admin_roles'),
    # Admin APIs
    path('api/admin/usuarios/<int:pk>/editar/', AdminUsuarioEditAPIView.as_view(), name='admin-usuario-editar'),
    path('api/admin/usuarios/crear/', AdminUsuarioCreateAPIView.as_view(), name='admin-usuario-crear'),
    path('api/admin/roles/<int:pk>/permisos/', AdminRolPermisosAPIView.as_view(), name='admin-rol-permisos'),
    path('api/admin/usuarios/<int:pk>/toggle-demo/', AdminToggleDemoAPIView.as_view(), name='admin-toggle-demo'),
    # Suspensiones
    path('suspendido/', views.suspendido_view, name='suspendido'),
    path('panel-admin/suspensiones/', views.admin_suspensiones, name='admin_suspensiones'),
    path('api/admin/suspensiones/<int:pk>/toggle/', AdminSuspensionToggleAPIView.as_view(), name='admin-suspension-toggle'),
    # Soporte
    path('soporte/', views.panelSoporte, name='panel_soporte'),
    path('api/soporte/', TicketCreateAPIView.as_view(), name='ticket-create'),
    path('api/soporte/list/', TicketListAPIView.as_view(), name='ticket-list'),
    path('panel-admin/soporte/', views.admin_soporte, name='admin_soporte'),
    path('api/admin/soporte/<int:pk>/', AdminTicketUpdateAPIView.as_view(), name='admin-ticket-update'),
    # Exportaciones Excel
    path('exportar/auditoria/<int:pk>/excel/', views.exportar_auditoria_excel, name='exportar_auditoria_excel'),
    path('exportar/historial/excel/', views.exportar_historial_excel, name='exportar_historial_excel'),
    path('exportar/carnets/excel/', views.exportar_carnets_excel, name='exportar_carnets_excel'),
    path('exportar/empleados/excel/', views.exportar_empleados_excel, name='exportar_empleados_excel'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)