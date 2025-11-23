from django.db import models
from django.core.exceptions import ValidationError

class Marca(models.Model):
    idMarcaPK = models.AutoField(primary_key=True)
    nombreMarca = models.CharField(max_length=100, unique=True)
    estado = models.BooleanField(default=True)
    # 🛑 NUEVOS CAMPOS DE PERSONALIZACIÓN 🛑
    logo = models.ImageField(upload_to='logos_marcas/', null=True, blank=True)
    color_primario = models.CharField(max_length=7, default='#D7000F', help_text="Formato HEX, ej: #D7000F")
    color_secundario = models.CharField(max_length=7, default='#2d2d2d', help_text="Formato HEX")
    
    # Campo para el ícono del navegador (Favicon)
    favicon = models.ImageField(upload_to='favicons/', null=True, blank=True)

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
