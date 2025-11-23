from django.db import models

class Pregunta(models.Model):
    idPreguntaPK = models.AutoField(primary_key=True)
    idCategoriaFK = models.ForeignKey(
        'Categoria',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='preguntas'
    )
    descripcionPregunta = models.CharField(max_length=500, null=True, blank=True)
    requiereEvidencia = models.BooleanField(default=False)
    estado = models.BooleanField(default=True)  # activa/inactiva
    orden = models.IntegerField(default=0, verbose_name='Orden en la Categoría')

    class Meta:
        verbose_name = "Pregunta"
        verbose_name_plural = "Preguntas"
        ordering = ['idCategoriaFK', 'idPreguntaPK']

    def __str__(self):
        categoria = self.idCategoriaFK.nombreCategoria if self.idCategoriaFK else "Sin categoría"
        return f"{self.descripcionPregunta} (Categoría: {categoria})"
