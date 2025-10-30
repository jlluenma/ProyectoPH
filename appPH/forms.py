from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Empleado, Usuario, Rol
#TODO: Hay un conflicto con la creación de usuarios, en el signup se crea con el auth de django y no en el model Usuarios 
class RegistroUsuarioForm(UserCreationForm):
    dni = forms.CharField(max_length=8, required=True, label="DNI del empleado")

    class Meta:
        model = User
        fields = ['username', 'email', 'password1', 'password2', 'dni']

    def clean_dni(self):
        dni = self.cleaned_data.get('dni')
        try:
            empleado = Empleado.objects.get(dni=dni, estado=True)
        except Empleado.DoesNotExist:
            raise forms.ValidationError("No existe un empleado activo con ese DNI.")

        # Verificar si ya tiene usuario asignado
        if hasattr(empleado, 'usuario'):
            raise forms.ValidationError("Este empleado ya tiene un usuario asignado.")

        # Verificar si su cargo está permitido
        cargos_validos = [
            "asistente gerencial",
            "asistente de tienda",
            "gerente de área",
            "gerente regional"
        ]
        if not empleado.cargo or not any(cargo in empleado.cargo.lower() for cargo in cargos_validos):
            raise forms.ValidationError("Solo empleados con cargos gerenciales o asistentes pueden registrarse.")

        return dni

    def save(self, commit=True):
        user = super().save(commit=False)
        user.save()

        empleado = Empleado.objects.get(dni=self.cleaned_data['dni'])
        cargo = empleado.cargo.lower()

        # Asignar rol
        if "Gerente Regional" in cargo:
            rol = Rol.objects.get(nombreRol__icontains="Gerente Regional")
        elif "Gerente de Área" in cargo:
            rol = Rol.objects.get(nombreRol__icontains="Gerente de Área")
        elif "Asistente Gerencial" in cargo:
            rol = Rol.objects.get(nombreRol__icontains="Asistente Gerencial")
        elif "asistente de tienda" in cargo:
            rol = Rol.objects.get(nombreRol__icontains="Asistente de Tienda")
        else:
            raise forms.ValidationError("No se encontró un rol válido para este cargo.")

        # Crear usuario en tu tabla
        Usuario.objects.create(
            user=user,
            idEmpleadoFK=empleado,
            idRolFK=rol,
            nombreUsuario=user.username,
            contrasenaHash=user.password,
            email=user.email,
            estado=True
        )

        print("Usuario registrado correctamente.")  # para depurar
        return user

