from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth.models import User
from django.db import transaction

from appPH.models import Usuario, Rol


class Command(BaseCommand):
    help = 'Crea un usuario en modo demostración (solo lectura).'

    def add_arguments(self, parser):
        parser.add_argument('--username', type=str, required=True, help='Nombre de usuario para login')
        parser.add_argument('--password', type=str, default='demo', help='Contraseña (default: demo)')
        parser.add_argument('--rol', type=str, default='Administrador', help='Rol a asignar (default: Administrador)')

    def handle(self, *args, **options):
        username = options['username']
        password = options['password']
        rol_nombre = options['rol']

        if User.objects.filter(username=username).exists():
            raise CommandError(f"El usuario '{username}' ya existe.")

        try:
            rol = Rol.objects.get(nombreRol__iexact=rol_nombre)
        except Rol.DoesNotExist:
            raise CommandError(f"El rol '{rol_nombre}' no existe. Ejecuta seed_permisos primero.")

        with transaction.atomic():
            user = User.objects.create_user(
                username=username,
                password=password,
                is_staff=False,
            )

            # El signal post_save(User) crea un Usuario automáticamente.
            # Lo actualizamos en vez de crear uno nuevo.
            usuario = user.cuenta_usuario
            usuario.idRolFK = rol
            usuario.idEmpleadoFK = None
            usuario.idJefeFK = None
            usuario.nombreUsuario = username
            usuario.estado = True
            usuario.esDemo = True
            usuario.save(update_fields=[
                'idRolFK', 'idEmpleadoFK', 'idJefeFK',
                'nombreUsuario', 'estado', 'esDemo',
            ])

        self.stdout.write(self.style.SUCCESS(
            f"Usuario demo '{username}' creado (rol: {rol.nombreRol})."
        ))
