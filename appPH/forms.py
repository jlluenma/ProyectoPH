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
            "gerente regional",
            "gerente de tienda"
        ]
        if not empleado.cargo or not any(
            cargo in empleado.cargo.lower() for cargo in cargos_validos
        ):
            raise forms.ValidationError(
                "Solo empleados con cargos gerenciales o asistentes pueden registrarse."
            )

        return dni

    def save(self, commit=True):
        user = super().save(commit=False)

        if commit:
            user.save()

        # Buscar al empleado por DNI
        empleado = Empleado.objects.get(dni=self.cleaned_data['dni'])

        # Asignar rol según cargo o 'Pendiente' por defecto
        cargo = (empleado.cargo or "").lower()
        if "gerente regional" in cargo:
            rol_qs = Rol.objects.filter(nombreRol__icontains="gerente regional")
        elif "gerente de área" in cargo or "gerente de area" in cargo:
            rol_qs = Rol.objects.filter(nombreRol__icontains="gerente de área")
        elif "asistente gerencial" in cargo:
            rol_qs = Rol.objects.filter(nombreRol__icontains="asistente gerencial")
        else:
            rol_qs = Rol.objects.filter(nombreRol__icontains="pendiente")  # <── este es el nuevo comportamiento

        rol_pendiente = rol_qs.first() if rol_qs.exists() else None

        # Operación atómica para evitar inconsistencias
        from django.db import transaction
        with transaction.atomic():
            usuario, created = Usuario.objects.get_or_create(
                user=user,
                defaults={
                    'idEmpleadoFK': empleado,
                    'idRolFK': rol_pendiente,
                    'nombreUsuario': user.username,
                    'email': user.email,
                    'estado': False
                }
            )

            # 🔧 NUEVO BLOQUE: si ya existía, forzamos asignar el empleado
            if not created:
                if usuario.idEmpleadoFK is None:
                    usuario.idEmpleadoFK = empleado
                    usuario.idRolFK = rol_pendiente
                    usuario.save()


        return usuario

class UsuarioUpdateForm(forms.ModelForm):
    """
    Formulario para que el propio usuario edite sus datos básicos.
    Se actualiza tanto el modelo User (Django Auth) como el modelo Usuario (Perfil).
    """
    first_name = forms.CharField(label="Nombre", max_length=150, required=False)
    last_name = forms.CharField(label="Apellidos", max_length=150, required=False)
    email = forms.EmailField(label="Correo Electrónico", required=True)

    class Meta:
        model = Usuario
        fields = ['nombreUsuario', 'first_name', 'last_name', 'email']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.user:
            self.fields['first_name'].initial = self.instance.user.first_name
            self.fields['last_name'].initial = self.instance.user.last_name
            self.fields['email'].initial = self.instance.user.email

    def clean_nombreUsuario(self):
        nombre_usuario = self.cleaned_data.get('nombreUsuario')
        if User.objects.filter(username=nombre_usuario).exclude(pk=self.instance.user.pk).exists():
            raise forms.ValidationError("Este nombre de usuario ya está en uso.")
        return nombre_usuario

    def save(self, commit=True):
        usuario = super().save(commit=False)
        
        # Actualizamos también el User de Django
        user_auth = usuario.user
        user_auth.first_name = self.cleaned_data['first_name']
        user_auth.last_name = self.cleaned_data['last_name']
        user_auth.email = self.cleaned_data['email']
        user_auth.username = self.cleaned_data['nombreUsuario'] # Sync username
        
        if commit:
            user_auth.save()
            usuario.save()
            
        return usuario
