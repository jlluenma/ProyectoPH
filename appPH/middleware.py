import logging
import time

logger = logging.getLogger('appPH')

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
