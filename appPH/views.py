from django.shortcuts import redirect, render
from django.contrib.auth import logout, login, authenticate
from django.shortcuts import render, redirect
from .models import Usuario
from .models import Auditoria
from .forms import RegistroUsuarioForm
# para crear usuarios
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm

def home(request):
    return render(request, 'html/index.html')

def SignIn(request):
    # muestra formulario y valida credenciales
    return render(request, 'html/signin.html', {
        'form': AuthenticationForm()
    })

def signup(request):
    if request.method == 'POST':
        form = RegistroUsuarioForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('signin')  # o a la página que quieras después del registro
    else:
        form = RegistroUsuarioForm()

    return render(request, 'html/signup.html', {'form': form})


def logout_view(request):
    logout(request)
    return redirect('home')
    
def lista_usuarios(request):
    usuarios = Usuario.objects.all()
    return render(request, 'usuarios/lista.html', {'usuarios': usuarios})

def registrar_usuario(request):
    if request.method == 'POST':
        # guardar usuario
        pass
    return render(request, 'usuarios/registrar.html')

def lista_auditorias(request):
    auditorias = Auditoria.objects.all()
    return render(request, 'auditorias/lista.html', {'auditorias': auditorias})

def dashboard(request):
    total_usuarios = Usuario.objects.count()
    total_auditorias = Auditoria.objects.count()
    return render(request, 'dashboard.html', {
        'total_usuarios': total_usuarios,
        'total_auditorias': total_auditorias
    })
