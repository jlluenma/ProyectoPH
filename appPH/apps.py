from django.apps import AppConfig

class AppphConfig(AppConfig):
    # Esto solo es necesario si usas Django 3.2 o superior y quieres especificar
    # el tipo de campo auto-incrementable para las PKs que no lo tienen definido.
    default_auto_field = 'django.db.models.BigAutoField' 
    
    # El nombre de tu aplicación
    name = 'appPH' 

    def ready(self):
        """
        Método que se ejecuta cuando Django inicia la aplicación.
        Aquí importamos el módulo de señales para que los receptores se registren.
        """
        from . import signals