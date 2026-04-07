import logging
from datetime import date, timedelta

from django.shortcuts import redirect, render
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Count

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status

from django.db import transaction

from ..models import Usuario, Rol, Permiso, Tienda, Carnet, Empleado, Ticket
from ..serializers import AdminUsuarioEditSerializer, AdminUsuarioCreateSerializer, AdminRolPermisosSerializer

logger = logging.getLogger('appPH')


def _check_admin_access(request):
    """Verifica que el usuario tenga permiso admin_panel. Retorna (usuario, error_response)."""
    try:
        usuario = Usuario.objects.select_related('idRolFK').get(user=request.user)
    except Usuario.DoesNotExist:
        return None, redirect('signin')

    if not usuario.tiene_permiso('admin_panel'):
        messages.error(request, "No tienes permiso para acceder al panel de administración.")
        return None, redirect('home')

    return usuario, None


@login_required(login_url='signin')
def admin_dashboard(request):
    usuario, error = _check_admin_access(request)
    if error:
        return error

    hoy = date.today()
    limite_30d = hoy + timedelta(days=30)

    pendientes_count = Usuario.objects.filter(estado=False).count()
    usuarios_activos = Usuario.objects.filter(estado=True).count()
    tiendas_activas = Tienda.objects.filter(estado=True).count()
    carnets_por_vencer = Carnet.objects.filter(
        idEmpleadoFK__estado=True,
        fechaVencimiento__lte=limite_30d
    ).count()

    # Distribución de roles
    roles_data = (
        Usuario.objects.filter(estado=True, idRolFK__isnull=False)
        .values('idRolFK__nombreRol')
        .annotate(count=Count('idUsuarioPK'))
        .order_by('-count')
    )
    total_activos = usuarios_activos or 1
    roles_distribucion = [
        {
            'rol': r['idRolFK__nombreRol'],
            'count': r['count'],
            'porcentaje': round((r['count'] / total_activos) * 100),
        }
        for r in roles_data
    ]

    tickets_abiertos = Ticket.objects.filter(estado='abierto').count()

    return render(request, 'html/admin/dashboard.html', {
        'active_section': 'dashboard',
        'pendientes_count': pendientes_count,
        'usuarios_activos': usuarios_activos,
        'tiendas_activas': tiendas_activas,
        'carnets_por_vencer': carnets_por_vencer,
        'roles_distribucion': roles_distribucion,
        'tickets_abiertos': tickets_abiertos,
    })


@login_required(login_url='signin')
def admin_usuarios(request):
    usuario, error = _check_admin_access(request)
    if error:
        return error

    # Filtros
    filtro_estado = request.GET.get('estado', '')
    filtro_rol = request.GET.get('rol', '')
    busqueda = request.GET.get('q', '').strip()

    qs = Usuario.objects.select_related('idRolFK', 'idEmpleadoFK', 'idEmpleadoFK__idTiendaFK').order_by('-idUsuarioPK')

    if filtro_estado == 'activo':
        qs = qs.filter(estado=True)
    elif filtro_estado == 'inactivo':
        qs = qs.filter(estado=False)

    if filtro_rol:
        qs = qs.filter(idRolFK__nombreRol__iexact=filtro_rol)

    if busqueda:
        from django.db.models import Q
        qs = qs.filter(
            Q(nombreUsuario__icontains=busqueda) |
            Q(idEmpleadoFK__nombres__icontains=busqueda) |
            Q(idEmpleadoFK__apellidosPater__icontains=busqueda) |
            Q(idEmpleadoFK__dni__icontains=busqueda)
        )

    # Paginación
    from django.core.paginator import Paginator
    paginator = Paginator(qs, 20)
    page = paginator.get_page(request.GET.get('page'))

    roles = Rol.objects.all().order_by('nombreRol')
    pendientes_count = Usuario.objects.filter(estado=False).count()

    # Jefes posibles (usuarios activos con roles gerenciales)
    jefes = Usuario.objects.filter(
        estado=True,
        idRolFK__isnull=False,
    ).select_related('idRolFK').order_by('nombreUsuario')

    tickets_abiertos = Ticket.objects.filter(estado='abierto').count()

    return render(request, 'html/admin/usuarios.html', {
        'active_section': 'usuarios',
        'breadcrumb_title': 'Usuarios',
        'usuarios': page,
        'roles': roles,
        'jefes': jefes,
        'pendientes_count': pendientes_count,
        'filtro_estado': filtro_estado,
        'filtro_rol': filtro_rol,
        'busqueda': busqueda,
        'puede_editar': usuario.tiene_permiso('usuario_editar'),
        'puede_crear': usuario.tiene_permiso('usuario_crear'),
        'usuario_actual_pk': usuario.idUsuarioPK,
        'tickets_abiertos': tickets_abiertos,
    })


@login_required(login_url='signin')
def admin_roles(request):
    usuario, error = _check_admin_access(request)
    if error:
        return error

    roles = Rol.objects.prefetch_related('permisos').annotate(
        usuarios_count=Count('usuario')
    ).order_by('nombreRol')

    permisos = Permiso.objects.all().order_by('nombrePermiso')
    pendientes_count = Usuario.objects.filter(estado=False).count()

    # Agrupar permisos por entidad
    permisos_agrupados = {}
    for p in permisos:
        parts = p.nombrePermiso.split('_', 1)
        entidad = parts[0] if len(parts) > 1 else 'otro'
        if entidad not in permisos_agrupados:
            permisos_agrupados[entidad] = []
        permisos_agrupados[entidad].append(p)

    tickets_abiertos = Ticket.objects.filter(estado='abierto').count()

    return render(request, 'html/admin/roles.html', {
        'active_section': 'roles',
        'breadcrumb_title': 'Roles y Permisos',
        'roles': roles,
        'permisos_agrupados': permisos_agrupados,
        'pendientes_count': pendientes_count,
        'puede_editar_roles': usuario.tiene_permiso('rol_editar'),
        'tickets_abiertos': tickets_abiertos,
    })


# ─── API Views ──────────────────────────────────────────────────────

def _get_admin_usuario(request, permiso):
    """Devuelve (usuario_admin, error_response) verificando permiso."""
    try:
        usuario = Usuario.objects.select_related('idRolFK').get(user=request.user)
    except Usuario.DoesNotExist:
        return None, Response({"error": "Usuario no encontrado."}, status=status.HTTP_403_FORBIDDEN)
    if not usuario.tiene_permiso(permiso):
        return None, Response({"error": "Sin permiso."}, status=status.HTTP_403_FORBIDDEN)
    return usuario, None


class AdminUsuarioEditAPIView(APIView):
    """PATCH /api/admin/usuarios/<pk>/editar/ — Editar rol, estado, jefe."""
    permission_classes = [IsAuthenticated]

    def patch(self, request, pk):
        admin_usuario, error = _get_admin_usuario(request, 'usuario_editar')
        if error:
            return error

        try:
            target = Usuario.objects.select_related('idRolFK', 'idEmpleadoFK').get(idUsuarioPK=pk)
        except Usuario.DoesNotExist:
            return Response({"error": "Usuario no encontrado."}, status=status.HTTP_404_NOT_FOUND)

        # No se puede editar el propio rol/estado
        if target.idUsuarioPK == admin_usuario.idUsuarioPK:
            return Response({"error": "No puedes editar tu propio usuario."}, status=status.HTTP_400_BAD_REQUEST)

        serializer = AdminUsuarioEditSerializer(target, data=request.data, partial=True)
        if serializer.is_valid():
            # Solo admins pueden asignar el rol Administrador
            nuevo_rol = serializer.validated_data.get('idRolFK')
            if nuevo_rol and nuevo_rol.nombreRol.lower() == 'administrador':
                if not admin_usuario.idRolFK or admin_usuario.idRolFK.nombreRol.lower() != 'administrador':
                    return Response({"error": "Solo administradores pueden asignar el rol Administrador."}, status=status.HTTP_403_FORBIDDEN)

            serializer.save()
            logger.info("Admin %s editó usuario %s (pk=%s): campos=%s", admin_usuario.nombreUsuario, target.nombreUsuario, pk, list(serializer.validated_data.keys()))
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class AdminUsuarioCreateAPIView(APIView):
    """POST /api/admin/usuarios/crear/ — Crear usuario bypass signup."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        admin_usuario, error = _get_admin_usuario(request, 'usuario_crear')
        if error:
            return error

        serializer = AdminUsuarioCreateSerializer(data=request.data)
        if serializer.is_valid():
            usuario = serializer.save()
            logger.info("Admin %s creó usuario %s (pk=%s)", admin_usuario.nombreUsuario, usuario.nombreUsuario, usuario.idUsuarioPK)
            return Response({
                "idUsuarioPK": usuario.idUsuarioPK,
                "nombreUsuario": usuario.nombreUsuario,
                "rol": usuario.idRolFK.nombreRol if usuario.idRolFK else None,
                "estado": usuario.estado,
            }, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class AdminRolPermisosAPIView(APIView):
    """PATCH /api/admin/roles/<pk>/permisos/ — Setear permisos de un rol."""
    permission_classes = [IsAuthenticated]

    def patch(self, request, pk):
        admin_usuario, error = _get_admin_usuario(request, 'rol_editar')
        if error:
            return error

        try:
            rol = Rol.objects.get(idRolPK=pk)
        except Rol.DoesNotExist:
            return Response({"error": "Rol no encontrado."}, status=status.HTTP_404_NOT_FOUND)

        serializer = AdminRolPermisosSerializer(data=request.data)
        if serializer.is_valid():
            permisos_ids = serializer.validated_data['permisos']

            # Proteger permisos criticos del rol Administrador
            if rol.nombreRol.lower() == 'administrador':
                PERMISOS_CRITICOS = {'admin_panel', 'rol_editar', 'suspension_gestionar', 'usuario_editar'}
                nombres_nuevos = set(Permiso.objects.filter(
                    idPermisoPK__in=permisos_ids
                ).values_list('nombrePermiso', flat=True))
                faltantes = PERMISOS_CRITICOS - nombres_nuevos
                if faltantes:
                    return Response(
                        {"error": f"No se pueden quitar permisos criticos del Administrador: {', '.join(faltantes)}"},
                        status=status.HTTP_400_BAD_REQUEST
                    )

            rol.permisos.set(permisos_ids)
            logger.info("Admin %s actualizó permisos del rol %s: %s", admin_usuario.nombreUsuario, rol.nombreRol, permisos_ids)
            return Response({
                "rol": rol.nombreRol,
                "permisos_count": len(permisos_ids),
            })
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class AdminToggleDemoAPIView(APIView):
    """PATCH /api/admin/usuarios/<pk>/toggle-demo/ — Activar/desactivar modo demo."""
    permission_classes = [IsAuthenticated]

    def patch(self, request, pk):
        admin_usuario, error = _get_admin_usuario(request, 'usuario_editar')
        if error:
            return error

        try:
            target = Usuario.objects.get(idUsuarioPK=pk)
        except Usuario.DoesNotExist:
            return Response({"error": "Usuario no encontrado."}, status=status.HTTP_404_NOT_FOUND)

        if target.idUsuarioPK == admin_usuario.idUsuarioPK:
            return Response({"error": "No puedes cambiar tu propio modo demo."}, status=status.HTTP_400_BAD_REQUEST)

        target.esDemo = not target.esDemo
        target.save(update_fields=['esDemo'])
        logger.info("Admin %s toggle demo %s para usuario %s (pk=%s)", admin_usuario.nombreUsuario, target.esDemo, target.nombreUsuario, pk)
        return Response({"esDemo": target.esDemo, "nombreUsuario": target.nombreUsuario})


# ─── Suspensiones ────────────────────────────────────────────────────

def _get_tiendas_de_gerente_area(gerente_area):
    """
    Retorna queryset de Tiendas bajo la jurisdiccion de un Gerente de Area.
    Incluye tiendas con gerente subordinado y huerfanas con subordinado directo.
    """
    tiendas_con_gerente = Tienda.objects.filter(
        idGerenteFK__idJefeFK=gerente_area, estado=True
    )
    tiendas_huerfanas = Tienda.objects.filter(
        idGerenteFK__isnull=True, estado=True,
        empleado__usuario_sistema__idJefeFK=gerente_area
    )
    return (tiendas_con_gerente | tiendas_huerfanas).distinct()


def _get_usuarios_cascada(gerente_area):
    """
    Retorna queryset de Usuarios que serian afectados por la suspension de un GA.
    Incluye subordinados directos y usuarios de empleados en las tiendas del GA.
    Nunca incluye administradores.
    """
    tiendas = _get_tiendas_de_gerente_area(gerente_area)
    tienda_ids = tiendas.values_list('idTiendaPK', flat=True)

    # Usuarios con empleado en esas tiendas
    usuarios_tiendas = Usuario.objects.filter(
        idEmpleadoFK__idTiendaFK__in=tienda_ids
    ).exclude(idUsuarioPK=gerente_area.idUsuarioPK)

    # Subordinados directos del GA (que podrian no tener tienda)
    subordinados_directos = Usuario.objects.filter(
        idJefeFK=gerente_area
    ).exclude(idUsuarioPK=gerente_area.idUsuarioPK)

    # Nunca suspender administradores
    return (usuarios_tiendas | subordinados_directos).exclude(
        idRolFK__nombreRol='Administrador'
    ).distinct()


@login_required(login_url='signin')
def admin_suspensiones(request):
    usuario, error = _check_admin_access(request)
    if error:
        return error

    if not usuario.tiene_permiso('suspension_gestionar'):
        messages.error(request, "No tienes permiso para gestionar suspensiones.")
        return redirect('admin_dashboard')

    # Buscar el rol GA por contenido (evita problemas de tildes con iexact en SQLite)
    rol_ga = Rol.objects.filter(
        nombreRol__icontains='gerente de'
    ).filter(
        nombreRol__icontains='rea'
    ).first()

    ga_data = []
    if rol_ga:
        # Gerentes de Area activos
        gerentes_area = Usuario.objects.filter(
            idRolFK=rol_ga, estado=True,
        ).select_related('idRolFK', 'idEmpleadoFK', 'idEmpleadoFK__idTiendaFK').order_by('nombreUsuario')

        for ga in gerentes_area:
            tiendas = _get_tiendas_de_gerente_area(ga)
            ga_data.append({
                'usuario': ga,
                'tiendas': tiendas,
                'tiendas_count': tiendas.count(),
                'usuarios_afectados': _get_usuarios_cascada(ga).count(),
                'suspendidos_count': Usuario.objects.filter(suspendidoPor=ga).count(),
            })

        # GAs suspendidos (que podrian no estar en la lista de activos)
        gas_suspendidos = Usuario.objects.filter(
            idRolFK=rol_ga, suspendido=True,
        ).select_related('idRolFK', 'idEmpleadoFK')

        for ga in gas_suspendidos:
            if not any(d['usuario'].idUsuarioPK == ga.idUsuarioPK for d in ga_data):
                tiendas = _get_tiendas_de_gerente_area(ga)
                ga_data.append({
                    'usuario': ga,
                    'tiendas': tiendas,
                    'tiendas_count': tiendas.count(),
                    'usuarios_afectados': _get_usuarios_cascada(ga).count(),
                    'suspendidos_count': Usuario.objects.filter(suspendidoPor=ga).count(),
                })

    pendientes_count = Usuario.objects.filter(estado=False).count()

    tickets_abiertos = Ticket.objects.filter(estado='abierto').count()

    return render(request, 'html/admin/suspensiones.html', {
        'active_section': 'suspensiones',
        'breadcrumb_title': 'Suspensiones',
        'ga_data': ga_data,
        'pendientes_count': pendientes_count,
        'tickets_abiertos': tickets_abiertos,
    })


class AdminSuspensionToggleAPIView(APIView):
    """POST /api/admin/suspensiones/<pk>/toggle/ — Suspender/reactivar un GA y su cascada."""
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        admin_usuario, error = _get_admin_usuario(request, 'suspension_gestionar')
        if error:
            return error

        try:
            gerente_area = Usuario.objects.select_related('idRolFK').get(idUsuarioPK=pk)
        except Usuario.DoesNotExist:
            return Response({"error": "Usuario no encontrado."}, status=status.HTTP_404_NOT_FOUND)

        rol_nombre = gerente_area.idRolFK.nombreRol.lower() if gerente_area.idRolFK else ""
        if rol_nombre != "gerente de área":
            return Response({"error": "Solo se pueden suspender Gerentes de Area."}, status=status.HTTP_400_BAD_REQUEST)

        nueva_suspension = not gerente_area.suspendido

        with transaction.atomic():
            if nueva_suspension:
                # SUSPENDER: GA + cascada
                gerente_area.suspendido = True
                gerente_area.save(update_fields=['suspendido'])

                # Suspender usuarios en cascada (solo los que no estan ya suspendidos por otro GA)
                usuarios_cascada = _get_usuarios_cascada(gerente_area).filter(suspendido=False)
                afectados = usuarios_cascada.update(suspendido=True, suspendidoPor=gerente_area)

                logger.info(
                    "Admin %s SUSPENDIO a GA %s (pk=%s). %d usuarios afectados en cascada.",
                    admin_usuario.nombreUsuario, gerente_area.nombreUsuario, pk, afectados
                )
                return Response({
                    "suspendido": True,
                    "afectados": afectados,
                    "mensaje": f"Gerente suspendido. {afectados} usuarios afectados.",
                })
            else:
                # REACTIVAR: GA + todos los que fueron suspendidos POR este GA
                gerente_area.suspendido = False
                gerente_area.save(update_fields=['suspendido'])

                reactivados = Usuario.objects.filter(
                    suspendidoPor=gerente_area
                ).update(suspendido=False, suspendidoPor=None)

                logger.info(
                    "Admin %s REACTIVO a GA %s (pk=%s). %d usuarios reactivados.",
                    admin_usuario.nombreUsuario, gerente_area.nombreUsuario, pk, reactivados
                )
                return Response({
                    "suspendido": False,
                    "reactivados": reactivados,
                    "mensaje": f"Gerente reactivado. {reactivados} usuarios reactivados.",
                })
