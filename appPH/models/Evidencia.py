import os
from datetime import datetime
from django.db import models
from django.core.exceptions import ValidationError
from appPH.utils import evidencia_upload_path, comprimir_imagen_webp

class Evidencia(models.Model):
    idEvidenciaPK = models.AutoField(primary_key=True)
    idDetalleFK = models.ForeignKey('DetalleAuditoria', on_delete=models.CASCADE, related_name='archivos_adjuntos')
    archivo = models.FileField(upload_to=evidencia_upload_path)
    fechaSubido = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Evidencia"
        verbose_name_plural = "Evidencias"
        ordering = ['-fechaSubido']

    def clean(self):
        super().clean()
        
        # 1. Intentar obtener la Pregunta. Si idDetalleFK es None, la validación fallará
        # y luego se ejecutará la validación de ForeignKey.
        if not self.idDetalleFK:
            return 
            
        try:
            # Acceder directamente a la pregunta a través del detalle
            pregunta = self.idDetalleFK.idPreguntaFK
            
            # 2. Validar que la Pregunta exista y que el flag esté en True
            if pregunta and not pregunta.requiereEvidencia:
                # Usar diccionario para apuntar el error a un campo relacionado si es necesario
                raise ValidationError({
                    'archivo': "La pregunta asociada no requiere evidencia. No se puede subir el archivo."
                })
        except models.ObjectDoesNotExist:
            # Esto maneja el caso improbable de que idDetalleFK esté establecido, 
            # pero el objeto DetalleAuditoria no exista en la DB (error de integridad)
            raise ValidationError("El detalle de auditoría asociado no es válido o fue eliminado.")
        except Exception:
            # Manejar otros errores, como que idPreguntaFK sea NULL en DetalleAuditoria
             if self.idDetalleFK and not self.idDetalleFK.idPreguntaFK:
                 raise ValidationError("El detalle de auditoría no está asociado a una pregunta válida.")

    def save(self, *args, **kwargs):
        # CORRECCIÓN: Verificar extensión en lugar de PK
        # Si hay archivo Y el nombre NO termina en .webp, intentamos convertir
        if self.archivo and not self.archivo.name.lower().endswith('.webp'):
            try:
                self.archivo = comprimir_imagen_webp(self.archivo)
            except Exception as e:
                print(f"Error al convertir imagen a WebP: {e}")
                # Si falla la conversión, sigue guardando el original (fallback)
        
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Evidencia #{self.idEvidenciaPK} - {self.idDetalleFK}"

