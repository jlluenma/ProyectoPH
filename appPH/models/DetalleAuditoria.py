from django.db import models
from django.core.exceptions import ValidationError

class DetalleAuditoria(models.Model):
    idDetallePK = models.AutoField(primary_key=True)
    idAuditoriaFK = models.ForeignKey(
        'Auditoria',
        on_delete=models.CASCADE,
        related_name='detalles'
    )
    idPreguntaFK = models.ForeignKey(
        'Pregunta',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='detalles_preguntas'
    )
    verificacion = models.BooleanField(default=True)
    detalle = models.TextField(blank=True, null=True)
    # TODO: Requerir evidencia solo si la pregunta lo pide
    evidencia = models.FileField(
        upload_to='evidencias_auditoria/',
        blank=True,
        null=True
    )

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
        # 1️⃣ Evitar preguntas duplicadas en la misma auditoría
        if DetalleAuditoria.objects.filter(
            idAuditoriaFK=self.idAuditoriaFK,
            idPreguntaFK=self.idPreguntaFK
        ).exclude(idDetallePK=self.idDetallePK).exists():
            raise ValidationError("La pregunta ya está registrada en esta auditoría.")

        # 2️⃣ Si la pregunta requiere evidencia → debe tener archivo o comentario
        if self.idPreguntaFK and getattr(self.idPreguntaFK, 'requiereEvidencia', False):
            if not self.evidencia and not self.detalle:
                raise ValidationError(
                    "Esta pregunta requiere evidencia o un comentario."
                )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Auditoría {self.idAuditoriaFK.idAuditoriaPK} - Pregunta: {self.idPreguntaFK}"
