from django.db import models
from django.core.exceptions import ValidationError

class DetalleAuditoria(models.Model):
    idDetallePK = models.AutoField(primary_key=True)
    idAuditoriaFK = models.ForeignKey(
        'Auditoria',
        on_delete=models.CASCADE,
        related_name='items_auditoria'
    )
    idPreguntaFK = models.ForeignKey(
        'Pregunta',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='respuestas_detalle'
    )
    #verificacion = models.BooleanField(default=False)
    OPCIONES_VERIFICACION = [
        (1, 'Cumple'),
        (2, 'No Cumple'),
        (3, 'No Aplica'),
    ]
    verificacion = models.IntegerField(choices=OPCIONES_VERIFICACION, default=2)

    detalle = models.TextField(blank=True, null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['idAuditoriaFK', 'idPreguntaFK'],
                name='unique_pregunta_por_auditoria'
            )
        ]
        verbose_name = "Detalle de Auditoría"
        verbose_name_plural = "Detalles de Auditoría"

    def clean(self):
        super().clean()

        pass

    def save(self, *args, **kwargs):
        #self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Auditoría {self.idAuditoriaFK.idAuditoriaPK} - Pregunta: {self.idPreguntaFK}"
