import logging
from datetime import datetime, date, timedelta

from django.shortcuts import redirect, render
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required

from ..models import Usuario, Tienda, Carnet, Empleado

logger = logging.getLogger('appPH')


@login_required(login_url='signin')
def home(request):
    try:
        usuario = Usuario.objects.select_related('idRolFK', 'idEmpleadoFK__idTiendaFK').get(user=request.user)
    except Usuario.DoesNotExist:
        logout(request)
        return redirect('signin')

    rol_lower = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else None
    es_administrador = rol_lower == "administrador"

    # --- 0. CHEQUEOS DE SEGURIDAD (Lobby / Inactivo) ---
    if rol_lower == "pendiente":
        return redirect('lobby')
    if not usuario.estado or not usuario.idRolFK:
        logout(request)
        return redirect('signin')

    # --- 1. CÁLCULO DE PERMISOS ---
    puede_aprobar_usuarios = usuario.tiene_permiso('usuario_editar') or es_administrador

    puede_gestionar_tiendas = (
        usuario.tiene_permiso('tienda_editar') or
        es_administrador
    )

    ROLES_GESTION_VISIBLE = [
        "gerente de área", "gerente de area",
        "gerente regional",
        "administrador", "admin",
        "gerente de tienda"
    ]
    es_rol_gestion_visible = rol_lower in ROLES_GESTION_VISIBLE

    # 2. SISTEMA DE NOTIFICACIONES (CARNETS) ---
    notificaciones = []
    tiendas_ids_jurisdiccion = []

    # 2.1. Determinar Jurisdicción
    if rol_lower in ["gerente de tienda", "asistente gerencial"]:
        if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK_id:
            tiendas_ids_jurisdiccion = [usuario.idEmpleadoFK.idTiendaFK_id]

    elif rol_lower in ["gerente de área", "gerente regional"]:
        tiendas_ids_jurisdiccion = list(Tienda.objects.filter(
            idGerenteFK__idJefeFK=usuario
        ).values_list('idTiendaPK', flat=True))

    elif es_administrador:
        tiendas_ids_jurisdiccion = list(Tienda.objects.values_list('idTiendaPK', flat=True))

    # 2.2. Buscar Carnets por Vencer (O Vencidos recientemente)
    if tiendas_ids_jurisdiccion:
        hoy = date.today()
        fecha_limite = hoy + timedelta(days=30)

        carnets_proximos = Carnet.objects.filter(
            idEmpleadoFK__idTiendaFK__in=tiendas_ids_jurisdiccion,
            idEmpleadoFK__estado=True,
            fechaVencimiento__lte=fecha_limite
        ).select_related('idEmpleadoFK', 'idEmpleadoFK__idTiendaFK').order_by('fechaVencimiento')

        for carnet in carnets_proximos:
            dias_restantes = (carnet.fechaVencimiento - hoy).days
            nombre = carnet.idEmpleadoFK.nombres

            if dias_restantes < 0:
                 titulo = "Carnet Vencido"
                 mensaje = f"El carnet de {nombre} venció hace {abs(dias_restantes)} días."
                 tipo_alerta = 'urgente'
            else:
                 titulo = "Vencimiento Próximo"
                 mensaje = f"El carnet de {nombre} vence en {dias_restantes} días."
                 tipo_alerta = 'urgente' if dias_restantes <= 7 else 'aviso'

            notificaciones.append({
                'titulo': titulo,
                'mensaje': mensaje,
                'fecha': carnet.fechaVencimiento,
                'tipo': tipo_alerta,
                'url': 'panel_carnets'
            })

        # 2.4 Buscar Empleados SIN Carnet (Prioridad Alta)
        empleados_sin_carnet = Empleado.objects.filter(
            idTiendaFK__in=tiendas_ids_jurisdiccion,
            estado=True,
            documento_carnet__isnull=True
        ).select_related('idTiendaFK')

        for emp in empleados_sin_carnet:
             nombre = f"{emp.nombres} {emp.apellidosPater}"
             notificaciones.append({
                'titulo': 'Falta Carnet',
                'mensaje': f"El empleado {nombre} no tiene carnet registrado.",
                'fecha': hoy,
                'tipo': 'urgente',
                'url': 'panel_carnets'
            })

        notificaciones.sort(key=lambda x: (x['tipo'] != 'urgente', x['fecha']))

    logger.debug(f"Rol detectado: '{rol_lower}'")

    # --- 3. PERSONALIZACIÓN ---
    hora = datetime.now().hour
    if 6 <= hora < 12:
        saludo = "Buenos días"
    elif 12 <= hora < 19:
        saludo = "Buenas tardes"
    else:
        saludo = "Buenas noches"

    nombre_pila = usuario.nombreUsuario
    if usuario.idEmpleadoFK and usuario.idEmpleadoFK.nombres:
        nombre_pila = usuario.idEmpleadoFK.nombres.split()[0].title()
    elif usuario.user.first_name:
        nombre_pila = usuario.user.first_name

    return render(request, 'html/index.html', {
        'usuario': usuario,
        'rol': rol_lower,
        'saludo': saludo,
        'nombre_pila': nombre_pila,

        'puede_aprobar_usuarios': puede_aprobar_usuarios,
        'puede_gestionar_tiendas': puede_gestionar_tiendas,
        'es_rol_gestion_visible': es_rol_gestion_visible,

        'notificaciones': notificaciones,
    })
