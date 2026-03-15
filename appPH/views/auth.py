import logging

from django.shortcuts import redirect, render
from django.contrib.auth import logout, authenticate, login
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.contrib.auth.forms import AuthenticationForm
from django.db import DatabaseError
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST

from ..models import Usuario
from ..forms import RegistroUsuarioForm

logger = logging.getLogger('appPH')


def csrf_failure_view(request, reason=""):
    messages.warning(request, "Tu sesión expiró. Por favor, inicia sesión nuevamente.")
    return redirect('signin')


@ensure_csrf_cookie
def SignIn(request):
    # Evita recargar login si ya hay sesión
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)

        if form.is_valid():
            username = form.cleaned_data.get('username')
            password = form.cleaned_data.get('password')

            # 1. Verificar credenciales (Axes bloquea aquí si hay lockout)
            user = authenticate(request=request, username=username, password=password)

            if user is not None:
                # 2. VALIDACIÓN DE ESTADO
                try:
                    perfil = user.cuenta_usuario

                    if not perfil.estado:
                        form.add_error(None, "Tu cuenta está inactiva o pendiente de aprobación.")
                        return render(request, 'html/signin.html', {'form': form})

                    if perfil.suspendido and not user.is_superuser:
                        form.add_error(None, "Tu cuenta ha sido suspendida. Contacta al administrador.")
                        return render(request, 'html/signin.html', {'form': form})

                except AttributeError:
                    if not user.is_superuser:
                        form.add_error(None, "Error de perfil. Contacte al administrador.")
                        return render(request, 'html/signin.html', {'form': form})

                # 3. Si pasó la validación, INICIAR SESIÓN
                login(request, user)

                # Redirección basada en Rol (Pendiente -> Lobby)
                try:
                    if user.cuenta_usuario.idRolFK.nombreRol.lower() == "pendiente":
                        return redirect('lobby')
                except (AttributeError, Usuario.DoesNotExist):
                    pass

                return redirect('home')
            else:
                from axes.handlers.proxy import AxesProxyHandler
                if AxesProxyHandler.is_locked(request):
                    return redirect('signin')
                form.add_error(None, "Usuario o contraseña incorrectos.")
    else:
        form = AuthenticationForm()

    # Verificar si la IP/usuario está bloqueada para mostrar alerta en el template
    is_locked = False
    from axes.handlers.proxy import AxesProxyHandler
    if request.method == 'POST' and AxesProxyHandler.is_locked(request):
        is_locked = True

    return render(request, 'html/signin.html', {'form': form, 'axes_locked': is_locked})


def axes_lockout_response(request, credentials, *args, **kwargs):
    """Vista personalizada cuando Axes bloquea un usuario por exceso de intentos fallidos."""
    from axes.helpers import get_cool_off
    from django.conf import settings as conf_settings
    cooloff_minutes = int(getattr(conf_settings, 'AXES_COOLOFF_TIME', 0.5) * 60)
    messages.error(
        request,
        f"Cuenta bloqueada temporalmente por múltiples intentos fallidos. "
        f"Intenta de nuevo en {cooloff_minutes} minutos."
    )
    form = AuthenticationForm()
    return render(request, 'html/signin.html', {'form': form, 'axes_locked': True}, status=403)


def signup(request):
    if request.method == 'POST':
        form = RegistroUsuarioForm(request.POST)
        if form.is_valid():
            usuario = form.save()
            logger.info(f"Nuevo registro: Usuario=[{usuario.nombreUsuario}]")
            return redirect('signin')
    else:
        form = RegistroUsuarioForm()

    return render(request, 'html/signup.html', {'form': form})


@require_POST
def logout_view(request):
    try:
        logout(request)
    except DatabaseError:
        logger.error("Error de BD durante logout, forzando cierre de sesión", exc_info=True)
        request.session.flush()
    return redirect('signin')


@login_required
def suspendido_view(request):
    """Página que ven los usuarios suspendidos."""
    try:
        perfil = request.user.cuenta_usuario
        if not perfil.suspendido:
            return redirect('home')
    except AttributeError:
        return redirect('home')
    return render(request, 'html/suspendido.html')


@login_required
def lobby(request):
    try:
        usuario = request.user.cuenta_usuario
    except AttributeError:
        logout(request)
        return redirect('signin')

    if usuario.idRolFK and usuario.idRolFK.nombreRol.lower() != "pendiente":
        return redirect('home')

    return render(request, 'html/lobby.html')
