from django.apps import AppConfig


# Queda así?
class AppphConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'appPH'

class AppphConfig(AppConfig):
    name = 'appPH'
    def ready(self):
        import appPH.signals
