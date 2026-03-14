import logging
from datetime import date, timedelta

from django.shortcuts import redirect, render
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Count

from ..models import Usuario, Rol, Permiso, Tienda, Carnet

logger = logging.getLogger('appPH')


def _check_admin_access(request):
    """Verifica que el usuario tenga permiso admin_panel. Retorna (usuario, error_response)."""
    try:
        usuario = Usuario.objects.select_related('idRolFK').get(user=request.user)
    except Usuario.DoesNotExist:
        return None, redirect('signin')

    es_admin = usuario.idRolFK and usuario.idRolFK.nombreRol.lower() == "administrador"
    tiene_permiso = usuario.tiene_permiso('admin_panel')

    if not es_admin and not tiene_permiso:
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

    return render(request, 'html/admin/dashboard.html', {
        'active_section': 'dashboard',
        'pendientes_count': pendientes_count,
        'usuarios_activos': usuarios_activos,
        'tiendas_activas': tiendas_activas,
        'carnets_por_vencer': carnets_por_vencer,
        'roles_distribucion': roles_distribucion,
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

    return render(request, 'html/admin/usuarios.html', {
        'active_section': 'usuarios',
        'breadcrumb_title': 'Usuarios',
        'usuarios': page,
        'roles': roles,
        'pendientes_count': pendientes_count,
        'filtro_estado': filtro_estado,
        'filtro_rol': filtro_rol,
        'busqueda': busqueda,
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

    return render(request, 'html/admin/roles.html', {
        'active_section': 'roles',
        'breadcrumb_title': 'Roles y Permisos',
        'roles': roles,
        'permisos_agrupados': permisos_agrupados,
        'pendientes_count': pendientes_count,
    })
