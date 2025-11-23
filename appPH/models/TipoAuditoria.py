from django.db import models

class TipoAuditoria(models.Model):
    idTipoPK = models.AutoField(primary_key=True)
    nombreTipo = models.CharField(max_length=100, unique=True, verbose_name='Nombre del Tipo')
    descripcion = models.TextField(null=True, blank=True)

    class Meta:
        verbose_name = 'Tipo de Auditoría'
        verbose_name_plural = 'Tipos de Auditoría'

    def __str__(self):
        return self.nombreTipo