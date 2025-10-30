from django.db import models
from django.core.exceptions import ValidationError

class Marca(models.Model):
    idMarcaPK = models.AutoField(primary_key=True)
    nombreMarca = models.CharField(max_length=100, unique=True)
    estado = models.BooleanField(default=True)

    def __str__(self):
        return self.nombreMarca

    def clean(self):
        super().clean()

        # Validar que el nombre no esté vacío ni solo en espacios
        if not self.nombreMarca.strip():
            raise ValidationError("El nombre de la marca no puede estar vacío o contener solo espacios.")

        # Asegurar que no existan marcas activas con nombres similares
        nombre_normalizado = self.nombreMarca.strip().lower()
        if Marca.objects.exclude(pk=self.pk).filter(nombreMarca__iexact=nombre_normalizado, estado=True).exists():
            raise ValidationError("Ya existe una marca activa con un nombre similar.")

    class Meta:
        verbose_name = "Marca"
        verbose_name_plural = "Marcas"
