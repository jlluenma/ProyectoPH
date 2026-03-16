from django.db import models
from django.core.exceptions import ValidationError
from django.contrib.auth.models import User
from appPH.constantes import ROLES_GERENCIALES

# TODO: Cuando se cumprueba que el usuario creado tienen dni en el sistema y el gerencial, este al crearse debe asignarse al empleado con el mismo dni

class Usuario(models.Model):

    user = models.OneToOneField(User, on_delete=models.CASCADE, null=True, blank=True, related_name='cuenta_usuario')

    idUsuarioPK = models.AutoField(primary_key=True)
    #TODO: Manejar a los usuarios sin rol, que queden pendientes a aprovación y sin permisos
    idRolFK = models.ForeignKey('Rol', on_delete=models.PROTECT, null=True, blank=True)
    idJefeFK = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='subordinados')
    idEmpleadoFK = models.OneToOneField('Empleado', on_delete=models.CASCADE, null=True, blank=True, related_name='usuario_sistema')

    nombreUsuario = models.CharField(max_length=50, unique=True)
    email = models.EmailField(max_length=100, null=True, blank=True)
    numeroTelefono = models.CharField(max_length=50, null=True, blank=True)
    estado = models.BooleanField(default=False)

    # Suspensión por falta de pago (independiente de estado)
    suspendido = models.BooleanField(default=False)
    suspendidoPor = models.ForeignKey(
        'self', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='suspendidos_por_mi',
        help_text="Gerente de Área cuya suspensión cascadeó a este usuario"
    )

    # Modo demostración (solo lectura)
    esDemo = models.BooleanField(default=False)

    def __str__(self):
        rol_nombre = getattr(self.idRolFK, 'nombreRol', 'Sin Rol')
        return f"{self.nombreUsuario} ({rol_nombre})"

    def clean(self):
        super().clean()

        if not self.idRolFK:
            return

        rol_actual = self.idRolFK.nombreRol.lower()

        # Solo ciertos roles pueden tener usuario
        if rol_actual not in ROLES_GERENCIALES:
            raise ValidationError(
                {'idRolFK': f"El rol '{self.idRolFK.nombreRol}' no tiene permiso para tener usuario en el sistema."}
            )

        # Administradores no requieren empleado vinculado
        # Para todos los demás roles, idEmpleadoFK es obligatorio
        if rol_actual != "administrador" and not self.idEmpleadoFK:
            raise ValidationError(
                {'idEmpleadoFK': "Este rol requiere un empleado vinculado."}
            )

        # Si el empleado asociado está inactivo, el usuario no puede estar activo
        if self.idEmpleadoFK and self.estado and not self.idEmpleadoFK.estado:
            raise ValidationError(
                {'estado': "No se puede activar un usuario cuyo empleado está inactivo."}
            )

    def tiene_permiso(self, permiso):
        """
        Verifica si el rol del usuario tiene un permiso con ese nombre.
        """
        if not self.idRolFK:
            return False
        return self.idRolFK.permisos.filter(nombrePermiso=permiso).exists()

    class Meta:
        verbose_name = "Usuario"
        verbose_name_plural = "Usuarios"
