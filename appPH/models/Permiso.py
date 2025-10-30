from django.db import models

class Permiso(models.Model):
    idPermisoPK = models.AutoField(primary_key=True)
    nombrePermiso = models.CharField(max_length=100, unique=True)
    descripcion = models.TextField(null=True, blank=True)

    # Ejemplo: 'ver_carnet', 'editar_carnet', 'aprobar_auditoria', etc.

    def __str__(self):
        return self.nombrePermiso

    class Meta:
        verbose_name = "Permiso"
        verbose_name_plural = "Permisos"
        ordering = ['nombrePermiso']
