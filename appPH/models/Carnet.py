from django.db import models
from django.core.exceptions import ValidationError
from datetime import date, datetime
import os
from appPH.utils import get_tienda_path_components
from appPH.utils import carnet_upload_path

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
        self.full_clean()
        super().save(*args, **kwargs)


