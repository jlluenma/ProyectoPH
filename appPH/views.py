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
    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            username = form.cleaned_data.get('username')
            password = form.cleaned_data.get('password')
            user = authenticate(username=username, password=password)
            if user is not None:
                login(request, user)
                return redirect('home')  # O la vista principal de tu sistema
            else:
                form.add_error(None, "Usuario o contraseña incorrectos.")
    else:
        form = AuthenticationForm()

    return render(request, 'html/signin.html', {'form': form})

def signup(request):
    if request.method == 'POST':
        form = RegistroUsuarioForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('signin')
    else:
        form = RegistroUsuarioForm()
    return render(request, 'html/signup.html', {'form': form})


def logout_view(request):
    logout(request)
    return redirect('home')
    
def lista_usuarios(request):
    usuarios = Usuario.objects.all()
    return render(request, 'usuarios/lista.html', {'usuarios': usuarios})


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
