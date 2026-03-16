import logging
import time

from django.http import JsonResponse
from django.shortcuts import redirect

logger = logging.getLogger('appPH')


def _get_perfil(request):
    """Obtiene cuenta_usuario cacheándolo en request para evitar queries repetidas."""
    if not hasattr(request, '_cached_perfil'):
        try:
            request._cached_perfil = request.user.cuenta_usuario
        except AttributeError:
            request._cached_perfil = None
    return request._cached_perfil


class SuspensionMiddleware:
    """
    Bloquea el acceso a usuarios suspendidos por falta de pago.
    Redirige a /suspendido/ para paginas, retorna 403 JSON para APIs.
    """
    EXEMPT_PREFIXES = ('/suspendido/', '/logout/', '/static/', '/media/')
    EXEMPT_EXACT = ('/',)

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        if (
            request.user.is_authenticated
            and path not in self.EXEMPT_EXACT
            and not path.startswith(self.EXEMPT_PREFIXES)
        ):
            perfil = _get_perfil(request)
            if perfil and perfil.suspendido and not request.user.is_superuser:
                if path.startswith('/api/'):
                    return JsonResponse(
                        {"error": "Cuenta suspendida."},
                        status=403
                    )
                return redirect('suspendido')

        return self.get_response(request)

class DemoMiddleware:
    """
    Bloquea escrituras (POST/PUT/PATCH/DELETE) para usuarios con esDemo=True.
    Las lecturas (GET) pasan libremente.
    """
    WRITE_METHODS = ('POST', 'PUT', 'PATCH', 'DELETE')
    EXEMPT_PATHS = ('/logout/',)

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (
            request.user.is_authenticated
            and request.method in self.WRITE_METHODS
            and request.path not in self.EXEMPT_PATHS
        ):
            perfil = _get_perfil(request)
            if perfil and perfil.esDemo:
                if request.path.startswith('/api/'):
                    return JsonResponse(
                        {"error": "Modo demostración — esta acción no está disponible", "demo": True},
                        status=403
                    )
                from django.contrib import messages
                messages.warning(request, "Modo demostración — esta acción no está disponible")
                return redirect(request.META.get('HTTP_REFERER', '/'))
        return self.get_response(request)


class AccessLogMiddleware:
    """
    Middleware para registrar cada petición HTTP con detalles relevantes:
    - Usuario
    - Método (GET, POST)
    - Ruta
    - Status Code
    - Tiempo de respuesta
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start_time = time.time()

        # Procesar la petición
        response = self.get_response(request)

        duration = time.time() - start_time

        # Identificar usuario
        user_str = "Anónimo"
        if request.user.is_authenticated:
            user_str = f"{request.user.username} (ID: {request.user.pk})"

        # Ignorar estáticos para no ensuciar el log
        if request.path.startswith('/static/') or request.path.startswith('/media/'):
            return response

        # Construir mensaje de log
        log_msg = (
            f"USER=[{user_str}] "
            f"METHOD=[{request.method}] "
            f"PATH=[{request.path}] "
            f"STATUS=[{response.status_code}] "
            f"TIME=[{duration:.2f}s]"
        )

        logger.info(log_msg)

        return response
