from django.db import models

class Categoria(models.Model):
    idCategoriaPK = models.AutoField(primary_key=True)
    nombreCategoria = models.CharField(max_length=50, unique=True)
    orden = models.IntegerField(default=0, verbose_name='Orden de Visualización')

    class Meta:
        verbose_name = "Categoría"
        verbose_name_plural = "Categorías"
        ordering = ['nombreCategoria']

    def __str__(self):
        return self.nombreCategoria
