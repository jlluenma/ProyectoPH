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
        if not self.idDetalleFK:
            return 
            
        try:
            pregunta = self.idDetalleFK.idPreguntaFK
            if pregunta and not pregunta.requiereEvidencia:
                raise ValidationError({
                    'archivo': "La pregunta asociada no requiere evidencia. No se puede subir el archivo."
                })
        except models.ObjectDoesNotExist:
            raise ValidationError("El detalle de auditoría asociado no es válido o fue eliminado.")
        except Exception:
             if self.idDetalleFK and not self.idDetalleFK.idPreguntaFK:
                 raise ValidationError("El detalle de auditoría no está asociado a una pregunta válida.")

    def save(self, *args, **kwargs):
        if self.archivo:
            es_webp = self.archivo.name.lower().endswith('.webp')
            if not es_webp and hasattr(self.archivo, 'file'):
                try:
                    nuevo_archivo = comprimir_imagen_webp(self.archivo)
                    if nuevo_archivo:
                        self.archivo = nuevo_archivo
                except Exception as e:
                    print(f"⚠️ Error crítico al convertir imagen Evidencia: {e}")

        self.full_clean()
        
        # 1. Guardamos el objeto (aquí se sube el archivo)
        super().save(*args, **kwargs)
        
        # 2. 🕵️‍♂️ DEBUG: Imprimimos la URL asignada
        print(f"\n📢 [EVIDENCIA GUARDADA] URL Final: {self.archivo.url}")
        if "cloudinary" in self.archivo.url:
            print("✅ ÉXITO: La imagen está en Cloudinary.")
        else:
            print("⚠️ AVISO: La imagen está en local (FileSystem).")

    def __str__(self):
        return f"Evidencia #{self.idEvidenciaPK} - {self.idDetalleFK}"

