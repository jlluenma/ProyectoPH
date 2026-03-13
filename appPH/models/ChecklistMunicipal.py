import os
import logging
from django.db import models
from django.core.exceptions import ValidationError
from appPH.utils import checklist_evidencia_upload_path, comprimir_imagen_webp

logger = logging.getLogger('appPH')


class ChecklistItem(models.Model):
    """Definicion de cada sub-pregunta del checklist municipal (datos semilla)."""
    TIPO_CHOICES = [
        ('normal', 'Normal'),
        ('fecha', 'Fecha'),
        ('carnet', 'Carnet'),
    ]

    idChecklistItemPK = models.AutoField(primary_key=True)
    descripcion = models.CharField(max_length=500)
    requiereEvidencia = models.BooleanField(default=True)
    requiereFecha = models.BooleanField(default=False)
    diasValidezFecha = models.IntegerField(null=True, blank=True)
    tipo = models.CharField(max_length=10, choices=TIPO_CHOICES, default='normal')
    orden = models.IntegerField(default=0)
    estado = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Checklist Item"
        verbose_name_plural = "Checklist Items"
        ordering = ['orden']

    def __str__(self):
        return f"{self.orden}. {self.descripcion[:60]}"


class ChecklistRespuesta(models.Model):
    """Respuesta por auditoria para cada sub-pregunta del checklist."""
    idChecklistRespuestaPK = models.AutoField(primary_key=True)
    idDetalleFK = models.ForeignKey(
        'DetalleAuditoria',
        on_delete=models.CASCADE,
        related_name='checklist_respuestas'
    )
    idChecklistItemFK = models.ForeignKey(
        'ChecklistItem',
        on_delete=models.CASCADE,
        related_name='respuestas'
    )
    cumple = models.BooleanField(default=False, null=True, blank=True)
    fecha = models.DateField(null=True, blank=True)
    observacion = models.TextField(null=True, blank=True)

    class Meta:
        verbose_name = "Checklist Respuesta"
        verbose_name_plural = "Checklist Respuestas"
        constraints = [
            models.UniqueConstraint(
                fields=['idDetalleFK', 'idChecklistItemFK'],
                name='unique_checklist_respuesta_por_detalle'
            )
        ]

    def __str__(self):
        estado = "Cumple" if self.cumple else "No Cumple"
        return f"Respuesta {self.idChecklistRespuestaPK} - {self.idChecklistItemFK.descripcion[:40]} ({estado})"


class EvidenciaChecklist(models.Model):
    """Evidencia para items del checklist municipal."""
    idEvidenciaChecklistPK = models.AutoField(primary_key=True)
    idChecklistRespuestaFK = models.ForeignKey(
        'ChecklistRespuesta',
        on_delete=models.CASCADE,
        related_name='evidencias_checklist'
    )
    archivo = models.FileField(upload_to=checklist_evidencia_upload_path)
    fechaSubido = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Evidencia Checklist"
        verbose_name_plural = "Evidencias Checklist"
        ordering = ['-fechaSubido']

    def save(self, *args, **kwargs):
        if self.archivo:
            es_webp = self.archivo.name.lower().endswith('.webp')
            if not es_webp and hasattr(self.archivo, 'file'):
                try:
                    nuevo_archivo = comprimir_imagen_webp(self.archivo)
                    if nuevo_archivo:
                        self.archivo = nuevo_archivo
                except Exception as e:
                    logger.warning(f"Error al convertir imagen EvidenciaChecklist: {e}")

        super().save(*args, **kwargs)

        if self.archivo:
            logger.debug(f"EvidenciaChecklist guardada: {self.archivo.url}")

    def __str__(self):
        return f"EvidenciaChecklist #{self.idEvidenciaChecklistPK} - Respuesta {self.idChecklistRespuestaFK_id}"
