import os
import logging
from django.db import models
from django.core.exceptions import ValidationError
from datetime import date, datetime
from appPH.utils import carnet_upload_path, comprimir_imagen_webp, get_tienda_path_components

logger = logging.getLogger('appPH')

class Carnet(models.Model):
    idCarnetPK = models.AutoField(primary_key=True)
    idEmpleadoFK = models.OneToOneField('Empleado', on_delete=models.CASCADE, related_name='documento_carnet')  
    fechaEmision = models.DateField(null=True, blank=True)
    fechaVencimiento = models.DateField()
    archivo = models.FileField(upload_to=carnet_upload_path, null=True, blank=True)
    codigo = models.CharField(max_length=50, null=True, blank=True, verbose_name="Código del Carnet")
    
    def __str__(self):
        empleado = self.idEmpleadoFK
        return f"Carnet de {empleado.nombres} {empleado.apellidosPater} - Vence: {self.fechaVencimiento}"

    @property
    def es_vigente(self):
        return self.fechaVencimiento >= date.today()

    def clean(self):
        super().clean()
        hoy = date.today()
        if self.fechaVencimiento is not None and self.fechaEmision is not None:
            if self.fechaVencimiento <= self.fechaEmision:
                raise ValidationError({
                    'fechaVencimiento': "La fecha de vencimiento debe ser posterior a la fecha de emisión."
                })
        if not self.pk and self.fechaVencimiento and self.fechaVencimiento < hoy:
             raise ValidationError({
                    'fechaVencimiento': "No se puede registrar un carnet con fecha de vencimiento pasada."
                })
        
    def save(self, *args, **kwargs):
        # Verificamos que realmente haya un archivo asociado (por nombre)
        if self.archivo and self.archivo.name:
            try:
                es_webp = self.archivo.name.lower().endswith('.webp')
                # Verificamos si tiene atributo de archivo abierto o accesible
                if not es_webp:
                     # Intentamos acceder al file de forma segura o pasamos
                    try:
                        nuevo_archivo = comprimir_imagen_webp(self.archivo)
                        if nuevo_archivo:
                            self.archivo = nuevo_archivo
                    except ValueError:
                         logger.debug("Carnet: no hay archivo físico asociado para comprimir.")
                    except Exception as e:
                        logger.warning(f"Error al comprimir Carnet: {e}")

            except Exception as e:
                 logger.warning(f"Error en procesamiento de imagen Carnet: {e}")
        
        self.full_clean()
        
        # 1. Guardamos el objeto
        super().save(*args, **kwargs)
        
        if self.archivo:
            logger.debug(f"Carnet guardado: {self.archivo.url}")



