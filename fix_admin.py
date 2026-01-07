import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'ProyectoPH.settings')
django.setup()

from appPH.models import Rol, Usuario, Empleado
from django.contrib.auth.models import User

def fix_admin_access():
    print("Iniciando reparación de acceso...")

    # 1. Corregir Typo en Rol
    try:
        # Buscar variantes mal escritas
        roles_mal = Rol.objects.filter(nombreRol__icontains="adminstrador")
        for r in roles_mal:
            print(f"Corrigiendo rol: {r.nombreRol} -> Administrador")
            r.nombreRol = "Administrador"
            r.save()
            
        # Asegurar que existe el rol correcto
        rol_admin, created = Rol.objects.get_or_create(nombreRol="Administrador")
        if created:
            print("Rol 'Administrador' creado.")
        else:
            print("Rol 'Administrador' ya existe y es correcto.")

    except Exception as e:
        print(f"Error gestionando roles: {e}")
        return

    # 2. Vincular Usuario 'jorge'
    try:
        user_django = User.objects.get(username='jorge')
        print(f"Usuario Django encontrado: {user_django.username}")

        # Buscar el empleado asociado (JORGE)
        # Asumo que el empleado se llama 'Jorge', si no, buscaré por el apellido o algo similar si falla.
        # El user dijo que trabaja allí como 'Part Time'.
        
        # Intentamos buscar un empleado que coincida con el nombre/apellido del superuser si tiene, 
        # o buscamos un empleado 'Jorge'.
        empleado = Empleado.objects.filter(nombres__icontains="Jorge").first()
        
        if not empleado:
            print("No se encontró un empleado 'Jorge'. Buscando empleados sin usuario...")
            empleado = Empleado.objects.filter(usuario_sistema__isnull=True).first()
            
        if not empleado:
            print("CRITICAL: No se encontró ningún empleado para vincular.")
            return

        print(f"Vinculando a empleado: {empleado.nombres} {empleado.apellidosPater} ({empleado.cargo})")

        # Crear/Actualizar Usuario
        usuario, created = Usuario.objects.get_or_create(
            user=user_django,
            defaults={
                'nombreUsuario': user_django.username,
                'email': user_django.email,
                'idRolFK': rol_admin,
                'idEmpleadoFK': empleado,
                'estado': True
            }
        )
        
        if not created:
            print("El Perfil Usuario ya existía. Actualizando...")
            usuario.idRolFK = rol_admin
            usuario.idEmpleadoFK = empleado
            usuario.estado = True
            usuario.save()

        print(f"✅ ÉXITO: Usuario '{usuario.nombreUsuario}' vinculado como '{usuario.idRolFK.nombreRol}'.")

    except User.DoesNotExist:
        print("❌ Error: No existe el usuario Django 'superjorge'.")
    except Exception as e:
        print(f"❌ Error vinculando usuario: {e}")

if __name__ == '__main__':
    fix_admin_access()
