from django.db import models
from django.core.exceptions import ValidationError
from datetime import date

class Carnet(models.Model):
    idCarnetPK = models.AutoField(primary_key=True)
    idEmpleadoFK = models.OneToOneField('Empleado', on_delete=models.CASCADE, related_name='carnet')  
    # OneToOne: cada empleado tiene 0 o 1 carnet
    # yy/mm/dd
    fechaEmision = models.DateField()
    fechaVencimiento = models.DateField()
    rutaArchivo = models.CharField(max_length=400)
    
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

        # Validar fechas
        if self.fechaVencimiento is not None and self.fechaEmision is not None:
            if self.fechaVencimiento <= self.fechaEmision:
                raise ValidationError("La fecha de vencimiento debe ser posterior a la fecha de emisión.")
        

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

        # Para obtener todos los carnets vencidos:
        #carnets_vencidos = Carnet.objects.filter(fechaVencimiento__lt=date.today())

        # Para obtener todos los carnets vigentes:
        #carnets_vigentes = Carnet.objects.filter(fechaVencimiento__gte=date.today())
