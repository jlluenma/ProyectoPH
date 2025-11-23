from django.db import models
from django.core.exceptions import ValidationError


class Tienda(models.Model):
    idTiendaPK = models.AutoField(primary_key=True)
    idMarcaFK = models.ForeignKey('Marca', on_delete=models.PROTECT)
    idGerenteFK = models.ForeignKey(
        'Usuario',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tiendas_a_cargo'
    )

    codigoTienda = models.CharField(max_length=50, unique=True)
    departamento = models.CharField(max_length=100)
    provincia = models.CharField(max_length=100)
    distrito = models.CharField(max_length=100)
    direccion = models.CharField(max_length=300)
    estado = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.codigoTienda} - {self.departamento}, {self.provincia}"

    def clean(self):
        super().clean()

        # Si tiene gerente asignado
        if self.idGerenteFK:
            rol = self.idGerenteFK.idRolFK.nombreRol.lower()

            # Solo roles gerenciales pueden ser asignados
            roles_permitidos = ["gerente de tienda", "asistente gerencial", "gerente regional", "gerente de área"]
            if rol not in roles_permitidos:
                raise ValidationError("Solo un usuario con rol gerencial puede ser asignado como gerente de tienda.")

            # El gerente debe estar activo
            if not self.idGerenteFK.estado:
                raise ValidationError("El gerente asignado debe estar activo.")

            # Un mismo gerente de tienda o asistente no puede gestionar más de una tienda
            if rol in ["gerente de tienda", "asistente gerencial"]:
                otras = Tienda.objects.filter(idGerenteFK=self.idGerenteFK).exclude(pk=self.pk)
                if otras.exists():
                    raise ValidationError(
                        f"El usuario '{self.idGerenteFK.nombreUsuario}' ya está asignado a otra tienda."
                    )

    class Meta:
        verbose_name = "Tienda"
        verbose_name_plural = "Tiendas"
