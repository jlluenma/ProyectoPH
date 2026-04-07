from django.core.management.base import BaseCommand
from appPH.models import Permiso, Rol


# Catálogo completo de permisos: (nombrePermiso, descripcion)
CATALOGO_PERMISOS = [
    # Panel admin
    ('admin_panel', 'Acceder a /panel-admin/'),

    # Usuarios
    ('usuario_ver', 'Ver listado de usuarios'),
    ('usuario_crear', 'Crear usuarios (bypass signup)'),
    ('usuario_editar', 'Editar rol, estado, jefe de usuarios'),
    ('usuario_aprobar', 'Aprobar usuarios pendientes'),

    # Tiendas
    ('tienda_ver', 'Ver listado de tiendas'),
    ('tienda_crear', 'Crear nuevas tiendas'),
    ('tienda_editar', 'Editar datos de tienda, asignar gerente'),
    ('tienda_desactivar', 'Desactivar tiendas'),

    # Empleados
    ('empleado_ver', 'Ver listado de empleados'),
    ('empleado_crear', 'Crear empleados individuales'),
    ('empleado_editar', 'Editar datos de empleados'),
    ('empleado_importar', 'Importar empleados desde Excel'),

    # Carnets
    ('carnet_ver', 'Ver carnets'),
    ('carnet_crear', 'Crear/renovar carnets'),
    ('carnet_importar', 'Importar carnets desde Excel'),
    ('carnet_escanear', 'Escanear foto de carnet'),

    # Auditorías
    ('auditoria_ver', 'Ver auditorías'),
    ('auditoria_crear', 'Iniciar nuevas auditorías'),
    ('auditoria_editar', 'Editar respuestas de auditorías activas'),
    ('auditoria_configurar', 'Gestionar TipoAuditoria, Categoria, Pregunta'),

    # Checklist
    ('checklist_ver', 'Ver checklist'),
    ('checklist_editar', 'Responder checklist'),
    ('checklist_configurar', 'Gestionar ChecklistItems'),

    # Roles y permisos
    ('rol_ver', 'Ver roles y sus permisos'),
    ('rol_editar', 'Modificar permisos de un rol'),

    # Reportes
    ('reporte_ver', 'Ver reportes y dashboards'),
    ('reporte_exportar', 'Exportar PDF/Excel'),

    # Suspensiones
    ('suspension_gestionar', 'Suspender/reactivar acceso de Gerentes de Area'),

    # Soporte
    ('soporte_crear', 'Crear tickets de soporte'),
    ('soporte_ver', 'Ver tickets de soporte propios'),
    ('soporte_gestionar', 'Gestionar todos los tickets de soporte'),
]


# Asignación por defecto: rol_nombre -> [lista de permisos]
PERMISOS_POR_ROL = {
    'Administrador': [p[0] for p in CATALOGO_PERMISOS],  # Todos

    'Gerente Regional': [
        'usuario_ver', 'usuario_aprobar',
        'tienda_ver',
        'empleado_ver',
        'carnet_ver',
        'auditoria_ver',
        'checklist_ver',
        'reporte_ver', 'reporte_exportar',
        'soporte_crear', 'soporte_ver',
    ],

    'Gerente de Área': [
        'usuario_ver', 'usuario_aprobar',
        'tienda_ver', 'tienda_crear', 'tienda_editar',
        'empleado_ver', 'empleado_crear', 'empleado_editar', 'empleado_importar',
        'carnet_ver', 'carnet_crear', 'carnet_importar', 'carnet_escanear',
        'auditoria_ver',
        'checklist_ver',
        'reporte_ver', 'reporte_exportar',
        'soporte_crear', 'soporte_ver',
    ],

    'Gerente de Tienda': [
        'tienda_ver',
        'empleado_ver', 'empleado_crear', 'empleado_editar',
        'carnet_ver', 'carnet_crear', 'carnet_importar', 'carnet_escanear',
        'auditoria_ver', 'auditoria_crear', 'auditoria_editar',
        'checklist_ver', 'checklist_editar',
        'reporte_ver',
        'soporte_crear', 'soporte_ver',
    ],

    'Asistente Gerencial': [
        'tienda_ver',
        'empleado_ver',
        'carnet_ver', 'carnet_crear', 'carnet_escanear',
        'auditoria_ver', 'auditoria_crear', 'auditoria_editar',
        'checklist_ver', 'checklist_editar',
        'reporte_ver',
        'soporte_crear', 'soporte_ver',
    ],
}


class Command(BaseCommand):
    help = 'Crea permisos del catálogo y los asigna a roles por defecto. Idempotente.'

    def handle(self, *args, **options):
        # 1. Crear/actualizar permisos
        creados = 0
        for nombre, descripcion in CATALOGO_PERMISOS:
            _, created = Permiso.objects.update_or_create(
                nombrePermiso=nombre,
                defaults={'descripcion': descripcion}
            )
            if created:
                creados += 1

        self.stdout.write(f"Permisos: {creados} creados, {len(CATALOGO_PERMISOS) - creados} ya existían.")

        # 2. Asignar permisos a roles
        for rol_nombre, permisos_nombres in PERMISOS_POR_ROL.items():
            try:
                rol = Rol.objects.get(nombreRol__iexact=rol_nombre)
            except Rol.DoesNotExist:
                self.stdout.write(self.style.WARNING(f"  Rol '{rol_nombre}' no existe, saltando."))
                continue

            permisos = Permiso.objects.filter(nombrePermiso__in=permisos_nombres)
            rol.permisos.set(permisos)
            self.stdout.write(f"  {rol_nombre}: {permisos.count()} permisos asignados.")

        self.stdout.write(self.style.SUCCESS("seed_permisos completado."))
