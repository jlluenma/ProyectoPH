from django.shortcuts import redirect, render
from django.contrib.auth import logout, login, authenticate
from django.contrib.auth.decorators import login_required
from .models import Usuario
from .models import Auditoria
from .forms import RegistroUsuarioForm
# para crear usuarios
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm

# TODO: Comprobar que el usuario tenga una sesión activa antes de entrar al sistema
# TODO: Comprobar actualización de estado y si es gerencial el nuevo usuario para permitirle entrar al home, en lugar del lobby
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
                # Si el rol es 'Pendiente', al lobby
                if user.usuario.idRolFK.nombreRol.lower() == "pendiente":
                    return redirect('lobby')

            # Caso contrario, al home normal
                return redirect('home')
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

@login_required
def lobby(request):
    return render(request,'html/lobby.html')

def logout_view(request):
    logout(request)
    return redirect('home')

#def dashboard(request):
#   total_usuarios = Usuario.objects.count()
#    total_auditorias = Auditoria.objects.count()
#    return render(request, 'dashboard.html', {
#        'total_usuarios': total_usuarios,
#        'total_auditorias': total_auditorias
#    })
