from django.db import models
from django.core.exceptions import ValidationError
from django.contrib.auth.models import User

#TODO:  Sigue sin crearse usuarios en el modelo, solo en la autenticación de django (solucionado)
# TODO: Cuando se cumprueba que el usuario creado tienen dni en el sistema y el gerencial, este al crearse debe asignarse al empleado con el mismo dni

class Usuario(models.Model):

    user = models.OneToOneField(User, on_delete=models.CASCADE, null=True, blank=True, related_name='usuario')

    idUsuarioPK = models.AutoField(primary_key=True)
    #TODO: Manejar a los usuarios sin rol, que queden pendientes a aprovación y sin permisos
    idRolFK = models.ForeignKey('Rol', on_delete=models.PROTECT, null=True, blank=True)
    idJefeFK = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='subordinados')
    idEmpleadoFK = models.OneToOneField('Empleado', on_delete=models.CASCADE, null=True, blank=True, related_name='usuario')

    nombreUsuario = models.CharField(max_length=50, unique=True)
    #TODO: Cuando se crea usuario no se guarda el hash
    #contrasenaHash = models.CharField(max_length=700)
    email = models.EmailField(max_length=100, null=True, blank=True)
    numeroTelefono = models.CharField(max_length=50, null=True, blank=True)
    estado = models.BooleanField(default=False)

    def __str__(self):
        rol_nombre = getattr(self.idRolFK, 'nombreRol', 'Sin Rol')
        return f"{self.nombreUsuario} ({rol_nombre})"

    def clean(self):
        super().clean()

        rol_actual = self.idRolFK.nombreRol.lower()

        # Solo ciertos roles pueden tener usuario
        roles_permitidos = ["gerente regional", "gerente de área", "gerente de tienda", "asistente gerencial", "administrador"]
        if rol_actual not in roles_permitidos:
            raise ValidationError(
                {'idRolFK': f"El rol '{self.idRolFK.nombreRol}' no tiene permiso para tener usuario en el sistema."}
            )

        #if self.idEmpleadoFK and self.idEmpleadoFK.cargo:
            #if "gerente" not in self.idEmpleadoFK.cargo.lower() and "asistente" not in self.idEmpleadoFK.cargo.lower():
                #raise ValidationError({
            #'idEmpleadoFK': "Solo empleados con cargo gerencial o asistente pueden tener usuario."
        #})


        # Si el empleado asociado está inactivo, el usuario no puede estar activo
        if self.idEmpleadoFK and self.estado and not self.idEmpleadoFK.estado:
            raise ValidationError(
                {'estado': "No se puede activar un usuario cuyo empleado está inactivo."}
            )

    class Meta:
        verbose_name = "Usuario"
        verbose_name_plural = "Usuarios"
