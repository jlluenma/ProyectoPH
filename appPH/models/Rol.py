from django.db import models
from .Permiso import Permiso

class Rol(models.Model):
    idRolPK = models.AutoField(primary_key=True)
    nombreRol = models.CharField(max_length=100, unique=True)
    descripcion = models.TextField(null=True, blank=True)

    # Un rol tiene varios permisos, y un permiso puede pertenecer a varios roles
    permisos = models.ManyToManyField('Permiso', related_name='roles', blank=True)

    def __str__(self):
        return self.nombreRol

    class Meta:
        verbose_name = "Rol"
        verbose_name_plural = "Roles"
        ordering = ['nombreRol']
