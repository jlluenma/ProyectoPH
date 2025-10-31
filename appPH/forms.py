from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Empleado, Usuario, Rol
from django.db import transaction
from django import forms

#TODO: Hay un conflicto con la creación de usuarios, en el signup se crea con el auth de django y no en el model Usuarios (Solucionado) 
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

        if hasattr(empleado, 'usuario'):
            raise forms.ValidationError("Este empleado ya tiene un usuario asignado.")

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

        if commit:
            user.save()

        empleado = Empleado.objects.get(dni=self.cleaned_data['dni'])

        cargo = (empleado.cargo or "").lower()
        if "gerente regional" in cargo:
            rol_qs = Rol.objects.filter(nombreRol__icontains="gerente regional")
        elif "gerente de área" in cargo or "gerente de area" in cargo:
            rol_qs = Rol.objects.filter(nombreRol__icontains="gerente de área")
        elif "asistente gerencial" in cargo:
            rol_qs = Rol.objects.filter(nombreRol__icontains="asistente gerencial")
        #elif "asistente de tienda" in cargo:
            #rol_qs = Rol.objects.filter(nombreRol__icontains="asistente de tienda")
        else:
            rol_qs = Rol.objects.none()

        rol = rol_qs.first() if rol_qs.exists() else None

        if not commit:
            return user

        from django.db import transaction
        with transaction.atomic():
            usuario, created = Usuario.objects.get_or_create(
                user=user,
                defaults={
                    'idEmpleadoFK': empleado,
                    'idRolFK': rol,
                    'nombreUsuario': user.username,
                    'contrasenaHash': user.password,
                    'email': user.email,
                    'estado': True
                }
            )

        return usuario


