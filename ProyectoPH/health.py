from django.http import HttpResponse


class HealthCheckMiddleware:
    """
    Responde /healthz/ antes que cualquier otro middleware.

    Los probes de la plataforma (Cloud Run, Railway) llegan por HTTP interno y con
    un Host que no está en ALLOWED_HOSTS: si pasaran por SecurityMiddleware
    recibirían un 301 a HTTPS, y por CommonMiddleware un 400.
    No toca la base de datos para que un corte de BD no reinicie el contenedor.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path == '/healthz/':
            return HttpResponse('ok', content_type='text/plain')
        return self.get_response(request)
