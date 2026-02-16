from django.contrib import admin
from .models import *

# Registro de modelos principales
admin.site.register(Marca)
admin.site.register(Tienda)
admin.site.register(Empleado)
admin.site.register(Carnet)
#admin.site.register(Rol)
admin.site.register(Auditoria)
admin.site.register(DetalleAuditoria)
admin.site.register(Categoria)
admin.site.register(Pregunta)
admin.site.register(Permiso)
admin.site.register(Evidencia)
admin.site.register(TipoAuditoria)
admin.site.register(ChecklistItem)
admin.site.register(ChecklistRespuesta)
admin.site.register(EvidenciaChecklist)

@admin.register(Usuario)
class UsuarioAdmin(admin.ModelAdmin):
    list_display = ("nombreUsuario", "idRolFK", "idEmpleadoFK", "estado")
    list_filter = ("estado", "idRolFK")
    search_fields = ("nombreUsuario", "email")

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        # Filtrar los empleados que aparecen en el selector
        if db_field.name == "idEmpleadoFK":
            kwargs["queryset"] = Empleado.objects.filter(
                cargo__iregex=r'(gerente|asistente)',  # busca palabras que contengan 'gerente' o 'asistente'
                estado=True  # solo empleados activos
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

@admin.register(Rol)
class RolAdmin(admin.ModelAdmin):
    filter_horizontal = ('permisos',)