from django.db.models.signals import post_save
from django.dispatch import receiver
from django.contrib.auth.models import User
from .models import Usuario, Rol

@receiver(post_save, sender=User)
def crear_o_actualizar_usuario(sender, instance, created, **kwargs):
    if created:
        # crear perfil Usuario vacío o con datos por defecto
        rol_default = Rol.objects.filter(nombreRol__iexact='Pendiente').first()
        Usuario.objects.create(
        user=instance,
        idRolFK=rol_default,
        nombreUsuario=instance.username,
        email=instance.email
        )
    else:
        # sincronizar email/username si quieres
        try:
            perfil = instance.usuario
            perfil.nombreUsuario = instance.username
            perfil.email = instance.email
            perfil.save()
        except Usuario.DoesNotExist:
            # si no existe, puedes crearlo o ignorar
            pass
