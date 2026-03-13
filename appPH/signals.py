import os
import logging
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from django.contrib.auth.models import User
from .models import Usuario, Rol, Evidencia, Carnet
from django.core.exceptions import ValidationError

logger_signals = logging.getLogger('appPH')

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
        # Lógica de actualización (CORREGIDA para evitar recursión)
        try:
            perfil = instance.cuenta_usuario
            
            # Solo si los valores realmente cambian
            if perfil.nombreUsuario != instance.username or perfil.email != instance.email:
                perfil.nombreUsuario = instance.username
                perfil.email = instance.email
                
                # Usar update_fields para guardar SOLO los campos cambiados, y pasar raw=True
                # para saltarse las señales post_save del modelo Usuario
                perfil.save(update_fields=['nombreUsuario', 'email'])
        except Usuario.DoesNotExist:
            # Opción 1: Ignorar (tu implementación actual)
            pass
            # Opción 2: Si el perfil fue borrado manualmente, créalo de nuevo:
            # rol_default = Rol.objects.filter(nombreRol__iexact='Pendiente').first()
             
@receiver(post_delete, sender=Evidencia)
def evidencia_auto_delete_file_on_delete(sender, instance, **kwargs):
    """
    Borra el archivo físico del disco cuando se elimina el registro de Evidencia.
    """
    try:
        if instance.archivo:
            # FIX: Cloudinary no tiene .path, usar delete() directamente o verificar storage
            instance.archivo.delete(save=False)
    except Exception as e:
        logger_signals.warning(f"Error al borrar archivo de evidencia: {e}")

# --- Limpieza para Carnet ---
@receiver(post_delete, sender=Carnet)
def carnet_auto_delete_file_on_delete(sender, instance, **kwargs):
    """
    Borra el archivo físico del disco cuando se elimina el registro de Carnet.
    """
    try:
        if instance.archivo:
            instance.archivo.delete(save=False)
    except Exception as e:
        logger_signals.warning(f"Error al borrar archivo de carnet: {e}")

# NOTA: Si usas un archivo signals.py, debes asegurarte de registrarlo 
# en tu archivo apps.py (método ready).

# --- LOGGING SIGNALS ---
import logging
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed

logger = logging.getLogger('appPH')

@receiver(user_logged_in)
def log_user_login(sender, request, user, **kwargs):
    ip = request.META.get('REMOTE_ADDR') if request else 'Unknown'
    logger.info(f"✅ INICIO SESIÓN: Usuario=[{user.username} (ID: {user.pk})] IP=[{ip}]")

@receiver(user_logged_out)
def log_user_logout(sender, request, user, **kwargs):
    if user:
        logger.info(f"👋 CERRÓ SESIÓN: Usuario=[{user.username} (ID: {user.pk})]")
    else:
        logger.info("👋 CERRÓ SESIÓN: Usuario desconocido.")

@receiver(user_login_failed)
def log_user_login_failed(sender, credentials, request, **kwargs):
    username = credentials.get('username', 'Unknown')
    ip = request.META.get('REMOTE_ADDR') if request else 'Unknown'
    logger.warning(f"⚠️ FALLO DE LOGIN: Usuario=[{username}] IP=[{ip}]")