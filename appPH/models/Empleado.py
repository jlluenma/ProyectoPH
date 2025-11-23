from django.db import models
from django.forms import ValidationError

class Empleado(models.Model):
    idEmpleadoPK = models.AutoField(primary_key=True)
    idTiendaFK = models.ForeignKey('Tienda', on_delete=models.SET_NULL, null=True, blank=True)

    nombres = models.CharField(max_length=100)
    apellidosPater = models.CharField(max_length=200)
    apellidosMater = models.CharField(max_length=200)
    dni = models.CharField(max_length=8, unique=True, null=True, blank=True)
    carnetExtranjeria = models.CharField(max_length=20, unique=True, null=True, blank=True)
    
    cargo = models.CharField(max_length=100, blank=True, null=True)
    estado = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.nombres} {self.apellidosPater} ({self.cargo})"

    def clean(self):
        super().clean()
        
        # Validación simple de que al menos uno de los identificadores exista
        if not self.dni and not self.carnetExtranjeria:
            raise ValidationError(
                "El empleado debe tener un DNI o un Carnet de Extranjería registrado."
            )

    class Meta:
        verbose_name = "Empleado"
        verbose_name_plural = "Empleados"