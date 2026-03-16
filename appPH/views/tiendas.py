import json
import logging

from django.shortcuts import redirect
from django.contrib.auth.decorators import login_required
from django.utils.decorators import method_decorator
from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.views.generic import ListView, View
from django.shortcuts import get_object_or_404
from django.contrib.auth.models import User

from ..models import Usuario, Tienda, Empleado, Marca, Rol

logger = logging.getLogger('appPH')


@method_decorator(login_required(login_url='signin'), name='dispatch')
class GestionTiendasView(ListView):
    template_name = 'html/gestion_tiendas.html'
    context_object_name = 'tiendas'

    def dispatch(self, request, *args, **kwargs):
        try:
            self.usuario = Usuario.objects.get(user=request.user)
        except Usuario.DoesNotExist:
            logger.warning("Perfil de Usuario no encontrado para GestionTiendasView")
            messages.error(request, "Tu perfil de usuario no está configurado correctamente.")
            return redirect('home')
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        usuario = self.usuario
        rol_lower = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else ""

        if "administrador" in rol_lower:
            qs = Tienda.objects.select_related('idGerenteFK', 'idGerenteFK__idEmpleadoFK').prefetch_related('empleado_set').order_by('-idTiendaPK').all()
        else:
            q_filter = Q(idGerenteFK=usuario)

            if "gerente de área" in rol_lower or "gerente regional" in rol_lower:
                q_filter |= Q(idGerenteFK__idJefeFK=usuario)
                q_filter |= Q(idGerenteFK__isnull=True, empleado__usuario_sistema__idJefeFK=usuario)

            if "gerente de área" in rol_lower or "gerente regional" in rol_lower:
                qs = Tienda.objects.filter(q_filter).select_related('idGerenteFK', 'idGerenteFK__idEmpleadoFK').prefetch_related('empleado_set').distinct().order_by('estado', '-idTiendaPK')
            else:
                qs = Tienda.objects.filter(q_filter, estado=True).select_related('idGerenteFK', 'idGerenteFK__idEmpleadoFK').prefetch_related('empleado_set').distinct().order_by('-idTiendaPK')

        # Búsqueda
        busqueda = self.request.GET.get('q', '').strip()
        if busqueda:
            qs = qs.filter(
                Q(codigoTienda__icontains=busqueda) |
                Q(distrito__icontains=busqueda) |
                Q(direccion__icontains=busqueda)
            )
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['can_create_store'] = self.usuario.tiene_permiso('tienda_crear')
        context['busqueda'] = self.request.GET.get('q', '').strip()
        return context


@method_decorator(login_required(login_url='signin'), name='dispatch')
class TiendaCreateAPIView(View):
    def post(self, request):
        try:
            data = json.loads(request.body)
            usuario = Usuario.objects.get(user=request.user)
            rol_lower = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else ""

            if not usuario.tiene_permiso('tienda_crear'):
                return JsonResponse({'error': 'No tienes permisos para crear tiendas.'}, status=403)

            # Determinar Marca
            marca = None
            if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK:
                marca = usuario.idEmpleadoFK.idTiendaFK.idMarcaFK

            if not marca:
                tienda_existente = Tienda.objects.filter(idGerenteFK__idJefeFK=usuario).first()
                if tienda_existente:
                    marca = tienda_existente.idMarcaFK

            if not marca:
                 marca = Marca.objects.filter(estado=True).first()

            if not marca:
                 return JsonResponse({'error': 'No se pudo determinar la marca de la tienda. Contacte soporte.'}, status=400)

            with transaction.atomic():
                codigo = data.get('codigoTienda', '').strip().upper()
                if Tienda.objects.filter(codigoTienda=codigo).exists():
                    return JsonResponse({'error': f'El código {codigo} ya existe.'}, status=400)

                tienda = Tienda.objects.create(
                    idMarcaFK=marca,
                    codigoTienda=codigo,
                    departamento=data.get('departamento'),
                    provincia=data.get('provincia'),
                    distrito=data.get('distrito'),
                    direccion=data.get('direccion'),
                    estado=True
                )

                if data.get('asignarGerente'):
                    g_dni = data.get('g_dni', '').strip()
                    g_email = data.get('g_email', '').strip() or None

                    if not g_dni or len(g_dni) != 8:
                        raise Exception("El DNI del gerente debe tener 8 dígitos.")

                    empleado = Empleado.objects.filter(dni=g_dni).first()
                    if not empleado:
                        empleado = Empleado.objects.create(
                            idTiendaFK=tienda,
                            nombres=data.get('g_nombres', '').strip().upper(),
                            apellidosPater=data.get('g_apater', '').strip().upper(),
                            apellidosMater=data.get('g_amater', '').strip().upper(),
                            dni=g_dni,
                            cargo='Gerente de Tienda',
                            estado=True
                        )
                    else:
                        empleado.idTiendaFK = tienda
                        if "gerente" not in (empleado.cargo or "").lower():
                            empleado.cargo = "Gerente de Tienda"
                        empleado.save()

                    user_obj = None
                    if User.objects.filter(username=g_dni).exists():
                         user_obj = User.objects.get(username=g_dni)
                    else:
                         user_obj = User.objects.create_user(username=g_dni, email=g_email, password=g_dni)

                    try:
                        rol_gerente = Rol.objects.get(nombreRol__iexact="Gerente de Tienda")
                    except Rol.DoesNotExist:
                        rol_gerente = Rol.objects.create(nombreRol="Gerente de Tienda", descripcion="Responsable de tienda", estado=True)

                    try:
                        nuevo_perfil = Usuario.objects.get(user=user_obj)
                        nuevo_perfil.idRolFK = rol_gerente
                        nuevo_perfil.idJefeFK = usuario
                        nuevo_perfil.idEmpleadoFK = empleado
                        nuevo_perfil.save()
                    except Usuario.DoesNotExist:
                        nuevo_perfil = Usuario.objects.create(
                            user=user_obj,
                            idRolFK=rol_gerente,
                            idJefeFK=usuario,
                            idEmpleadoFK=empleado,
                            nombreUsuario=g_dni,
                            email=g_email,
                            estado=True
                        )

                    tienda.idGerenteFK = nuevo_perfil
                    tienda.save()

            return JsonResponse({'message': 'Tienda creada exitosamente.', 'id': tienda.pk})

        except Exception as e:
            logger.error(f"Error creando tienda: {e}")
            return JsonResponse({'error': 'Error interno del servidor.'}, status=500)


@method_decorator(login_required(login_url='signin'), name='dispatch')
class TiendaDeactivateAPIView(View):
    def post(self, request, pk):
        try:
            tienda = get_object_or_404(Tienda, pk=pk)
            usuario = Usuario.objects.get(user=request.user)

            puede_desactivar = usuario.tiene_permiso('tienda_desactivar')
            es_jefe_directo = False

            if not puede_desactivar:
                if tienda.idGerenteFK and tienda.idGerenteFK.idJefeFK == usuario:
                    es_jefe_directo = True
                elif tienda.idGerenteFK is None:
                    es_jefe_directo = Usuario.objects.filter(
                        idJefeFK=usuario, idEmpleadoFK__idTiendaFK=tienda
                    ).exists()

            if not (puede_desactivar or es_jefe_directo):
                 return JsonResponse({'error': 'No tienes permiso para dar de baja esta tienda.'}, status=403)

            with transaction.atomic():
                tienda.estado = False
                tienda.idGerenteFK = None
                tienda.save()

                tienda.empleado_set.update(estado=False)

                Usuario.objects.filter(idEmpleadoFK__idTiendaFK=tienda).update(estado=False)

            logger.warning(f"TIENDA DADA DE BAJA: Tienda=[{tienda.codigoTienda}] ID=[{tienda.pk}] por Usuario=[{request.user.username}]")
            return JsonResponse({'success': True, 'message': 'Tienda dada de baja correctamente.'})

        except Exception as e:
            logger.error(f"Error dando de baja tienda {pk}: {e}")
            return JsonResponse({'error': 'Error interno del servidor.'}, status=500)


@method_decorator(login_required(login_url='signin'), name='dispatch')
class TiendaActivateAPIView(View):
    def post(self, request, pk):
        try:
            tienda = get_object_or_404(Tienda, pk=pk)
            usuario = Usuario.objects.get(user=request.user)

            if tienda.estado:
                return JsonResponse({'error': 'Esta tienda ya está activa.'}, status=400)

            puede_activar = usuario.tiene_permiso('tienda_activar')
            es_jefe_directo = False

            if not puede_activar:
                rol_lower = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else ""
                if "administrador" in rol_lower:
                    es_jefe_directo = True
                elif "gerente de área" in rol_lower or "gerente regional" in rol_lower:
                    # Verificar jurisdiccion: el gerente debe tener subordinados
                    # vinculados a esta tienda (el link idJefeFK persiste tras la baja)
                    es_jefe_directo = Usuario.objects.filter(
                        idJefeFK=usuario, idEmpleadoFK__idTiendaFK=tienda
                    ).exists()

            if not (puede_activar or es_jefe_directo):
                return JsonResponse({'error': 'No tienes permiso para reactivar esta tienda.'}, status=403)

            with transaction.atomic():
                tienda.estado = True
                tienda.save()

                tienda.empleado_set.update(estado=True)

                Usuario.objects.filter(idEmpleadoFK__idTiendaFK=tienda).update(estado=True)

            logger.info(f"TIENDA REACTIVADA: Tienda=[{tienda.codigoTienda}] ID=[{tienda.pk}] por Usuario=[{request.user.username}]")
            return JsonResponse({'success': True, 'message': 'Tienda reactivada correctamente.'})

        except Exception as e:
            logger.error(f"Error reactivando tienda {pk}: {e}")
            return JsonResponse({'error': 'Error interno del servidor.'}, status=500)
