def demo_mode(request):
    es_demo = False
    if request.user.is_authenticated:
        # Reutiliza cache de _get_perfil si ya pasó por el middleware
        perfil = getattr(request, '_cached_perfil', None)
        if perfil is None:
            try:
                perfil = request.user.cuenta_usuario
            except AttributeError:
                perfil = None
        if perfil:
            es_demo = perfil.esDemo
    return {'es_demo': es_demo}
