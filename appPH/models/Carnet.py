from django.db import models
from django.core.exceptions import ValidationError
from datetime import date, datetime
import os
from appPH.utils import carnet_upload_path, comprimir_imagen_webp, get_tienda_path_components

class Carnet(models.Model):
    idCarnetPK = models.AutoField(primary_key=True)
    idEmpleadoFK = models.OneToOneField('Empleado', on_delete=models.CASCADE, related_name='documento_carnet')  
    # OneToOne: cada empleado tiene 0 o 1 carnet
    # yy/mm/dd
    fechaEmision = models.DateField()
    fechaVencimiento = models.DateField()
    archivo = models.FileField(upload_to=carnet_upload_path)
    
    def __str__(self):
        empleado = self.idEmpleadoFK
        return f"Carnet de {empleado.nombres} {empleado.apellidosPater} - Vence: {self.fechaVencimiento}"

    @property
    def es_vigente(self):
        """Calcula si el carnet está vigente."""
        return self.fechaVencimiento >= date.today()

    def clean(self):
        super().clean()
        hoy = date.today()

        # Validación 1: Emisión debe ser antes que Vencimiento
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
        # Verificamos si hay archivo y si no es ya un WebP
        if self.archivo and not self.archivo.name.lower().endswith('.webp'):
            
            # Verificación adicional: Solo intentar comprimir si es un archivo subido (en memoria o temp)
            # Esto evita errores si el archivo ya existe en disco y solo estamos editando otros campos.
            try:
                # Intentamos comprimir
                nuevo_archivo = comprimir_imagen_webp(self.archivo)
                self.archivo = nuevo_archivo
            except Exception as e:
                print(f"Error en save() del modelo: {e}")
        
        self.full_clean()
        super().save(*args, **kwargs)


