import getpass
from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth.models import User
from django.db import transaction

from appPH.models import Usuario, Rol


class Command(BaseCommand):
    help = 'Crea un usuario administrador sin requerir empleado. Para bootstrap inicial.'

    def add_arguments(self, parser):
        parser.add_argument('--username', type=str, required=True, help='Nombre de usuario para login')
        parser.add_argument('--email', type=str, default='', help='Email del administrador')

    def handle(self, *args, **options):
        username = options['username']
        email = options['email']

        if User.objects.filter(username=username).exists():
            raise CommandError(f"El usuario '{username}' ya existe.")

        # Pedir password de forma segura
        password = getpass.getpass('Password: ')
        password_confirm = getpass.getpass('Confirmar password: ')

        if password != password_confirm:
            raise CommandError("Las contraseñas no coinciden.")

        if len(password) < 8:
            raise CommandError("La contraseña debe tener al menos 8 caracteres.")

        # Obtener o crear el rol Administrador
        rol_admin, _ = Rol.objects.get_or_create(
            nombreRol__iexact='Administrador',
            defaults={'nombreRol': 'Administrador', 'descripcion': 'Acceso total al sistema', 'estado': True}
        )

        with transaction.atomic():
            user = User.objects.create_user(
                username=username,
                email=email,
                password=password,
                is_staff=False,
            )

            # Crear Usuario sin empleado, sin pasar por clean()
            Usuario.objects.create(
                user=user,
                idRolFK=rol_admin,
                idEmpleadoFK=None,
                idJefeFK=None,
                nombreUsuario=username,
                email=email,
                estado=True,
            )

        self.stdout.write(self.style.SUCCESS(
            f"Administrador '{username}' creado exitosamente."
        ))
