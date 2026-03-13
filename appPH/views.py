import os
from django.core.management import call_command
from django.forms import ValidationError
from django.shortcuts import redirect, render, get_object_or_404
from django.template.loader import render_to_string
from django.contrib.auth import logout, authenticate, login
from django.contrib.auth.decorators import login_required
from django.utils.decorators import method_decorator
from django.db import transaction, DatabaseError
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib import messages
from django.utils import timezone
from django.db.models import Q, Prefetch
from django.conf import settings
from .models import (Usuario, Rol, Pregunta, Auditoria, DetalleAuditoria, Evidencia,
                      TipoAuditoria, Tienda, Carnet, Empleado,
                      ChecklistItem, ChecklistRespuesta, EvidenciaChecklist)
from .forms import RegistroUsuarioForm, UsuarioUpdateForm
import logging

logger = logging.getLogger('appPH')
from datetime import datetime, date, timedelta
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions, generics
from rest_framework.parsers import MultiPartParser, FormParser
from weasyprint import HTML, CSS
from django.http import HttpResponse, JsonResponse
from django.views.generic.edit import UpdateView # Importamos UpdateView genérica
from django.views.generic import ListView, View
from django.urls import reverse_lazy

from .serializers import ( EvidenciaSerializer, DetalleAuditoriaSerializer,
                          AuditoriaCreacionSerializer, UsuarioEstadoSerializer, CarnetSerializer,
                          ChecklistRespuestaSerializer, EvidenciaChecklistSerializer)
from .utils import get_tienda_path_components
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from .models import Auditoria, DetalleAuditoria
from .utils import get_tienda_path_components

# CONSTANTE DE REGLA DE NEGOCIO
MAX_AUDIT_DURATION_HOURS = 24

def get_tiendas_jurisdiccion(user):
    """
    Retorna el set de IDs de tiendas a las que el usuario tiene acceso.
    Usado para validar propiedad en endpoints API.
    """
    try:
        usuario = Usuario.objects.select_related('idRolFK', 'idEmpleadoFK__idTiendaFK').get(user=user)
    except Usuario.DoesNotExist:
        return set()

    rol = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else ""
    ids = set()

    if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK_id:
        ids.add(usuario.idEmpleadoFK.idTiendaFK_id)

    if rol in ["gerente de área", "gerente regional"]:
        # Tiendas con gerente de tienda que es subordinado directo
        ids.update(Tienda.objects.filter(
            idGerenteFK__idJefeFK=usuario, estado=True
        ).values_list('idTiendaPK', flat=True))

        # Tiendas huérfanas (sin gerente) donde hay un subordinado directo trabajando
        # (ej: asistente gerencial cuyo idJefeFK apunta a este gerente de área)
        ids.update(Tienda.objects.filter(
            idGerenteFK__isnull=True,
            estado=True,
            empleado__usuario_sistema__idJefeFK=usuario
        ).values_list('idTiendaPK', flat=True))
    elif rol == "administrador":
        ids.update(Tienda.objects.values_list('idTiendaPK', flat=True))

    return ids

def check_and_expire_audit(auditoria):
    """
    Verifica si una auditoría activa ha excedido el tiempo máximo.
    Si es así, la cierra automáticamente (estado=False) y retorna True.
    Si sigue vigente, retorna False.
    """
    if not auditoria or not auditoria.estado:
        return False
        
    tiempo_transcurrido = timezone.now() - auditoria.fechaHora
    
    if tiempo_transcurrido > timedelta(hours=MAX_AUDIT_DURATION_HOURS):
        logger.info(f"Auditoría expirada: ID {auditoria.idAuditoriaPK}")
        
        # 🛑 FORCE CLOSE: Usamos update() para evitar que se dispare clean() y validaciones de evidencias incompletas.
        Auditoria.objects.filter(pk=auditoria.pk).update(
            estado=False,
            observaciones=(auditoria.observaciones or "") + " [CERRADA AUTOMÁTICAMENTE POR TIEMPO EXCEDIDO]"
        )
        return True
        
    return False

@login_required(login_url='signin')
def home(request):
    try:
        # Fetch user and role efficiently
        usuario = Usuario.objects.select_related('idRolFK', 'idEmpleadoFK__idTiendaFK').get(user=request.user)
    except Usuario.DoesNotExist:
        logout(request)
        return redirect('signin')

    rol_lower = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else None
    es_administrador = rol_lower == "administrador"

    # --- 0. CHEQUEOS DE SEGURIDAD (Lobby / Inactivo) ---
    # (Es importante mantener esto para que usuarios pendientes no vean el dashboard)
    if rol_lower == "pendiente":
        return redirect('lobby')
    if not usuario.estado or not usuario.idRolFK:
        logout(request)
        return redirect('signin')

    # --- 1. CÁLCULO DE PERMISOS ---

    # A. Solicitudes de Acceso
    puede_aprobar_usuarios = usuario.tiene_permiso('usuario_editar') or es_administrador
    
    # B. Gestión de Tiendas (Funcionalidad)
    puede_gestionar_tiendas = (
        usuario.tiene_permiso('tienda_editar') or
        # usuario.tiene_permiso('empleado_editar') or # Descomentar si es necesario
        es_administrador
    )
    
    # C. Gestión de Tiendas (Visibilidad Estructural para Roles Superiores)
    # 🛑 CORRECCIÓN: Esto debe estar FUERA de cualquier if/for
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
             # Use _id to avoid DB hit and ensure int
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

        # 2.3. Formatear (texto plano, sin HTML — el template se encarga del formato)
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
            
        # Ordenar notificaciones: Tipos urgentes primero, luego fecha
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
        'es_rol_gestion_visible': es_rol_gestion_visible, # Necesario para el if/else del template
        
        'notificaciones': notificaciones,
    })
    
from django.views.decorators.csrf import ensure_csrf_cookie

def csrf_failure_view(request, reason=""):
    messages.warning(request, "Tu sesión expiró. Por favor, inicia sesión nuevamente.")
    return redirect('signin')

@ensure_csrf_cookie
def SignIn(request):
    # Evita recargar login si ya hay sesión
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)

        # Axes intercepta authenticate() via AxesStandaloneBackend.
        # Si el usuario está bloqueado, authenticate() retorna None aunque
        # las credenciales sean correctas. form.is_valid() fallará.
        if form.is_valid():
            username = form.cleaned_data.get('username')
            password = form.cleaned_data.get('password')

            # 1. Verificar credenciales (Axes bloquea aquí si hay lockout)
            user = authenticate(request=request, username=username, password=password)

            if user is not None:
                # 2. VALIDACIÓN DE ESTADO
                try:
                    perfil = user.cuenta_usuario

                    # Si el estado es False, BLOQUEAR EL ACCESO
                    if not perfil.estado:
                        form.add_error(None, "Tu cuenta está inactiva o pendiente de aprobación.")
                        return render(request, 'html/signin.html', {'form': form})

                except AttributeError:
                    # El usuario existe en Django pero no tiene perfil 'Usuario'
                    if not user.is_superuser:
                        form.add_error(None, "Error de perfil. Contacte al administrador.")
                        return render(request, 'html/signin.html', {'form': form})

                # 3. Si pasó la validación, INICIAR SESIÓN
                login(request, user)

                # Redirección basada en Rol (Pendiente -> Lobby)
                try:
                    if user.cuenta_usuario.idRolFK.nombreRol.lower() == "pendiente":
                        return redirect('lobby')
                except (AttributeError, Usuario.DoesNotExist):
                    pass

                return redirect('home')
            else:
                # Credenciales inválidas o cuenta bloqueada por Axes
                from axes.handlers.proxy import AxesProxyHandler
                if AxesProxyHandler.is_locked(request):
                    return redirect('signin')
                form.add_error(None, "Usuario o contraseña incorrectos.")
    else:
        form = AuthenticationForm()

    # Verificar si la IP/usuario está bloqueada para mostrar alerta en el template
    is_locked = False
    from axes.handlers.proxy import AxesProxyHandler
    if request.method == 'POST' and AxesProxyHandler.is_locked(request):
        is_locked = True

    return render(request, 'html/signin.html', {'form': form, 'axes_locked': is_locked})


def axes_lockout_response(request, credentials, *args, **kwargs):
    """Vista personalizada cuando Axes bloquea un usuario por exceso de intentos fallidos."""
    from axes.helpers import get_cool_off
    from django.conf import settings as conf_settings
    cooloff_minutes = int(getattr(conf_settings, 'AXES_COOLOFF_TIME', 0.5) * 60)
    messages.error(
        request,
        f"Cuenta bloqueada temporalmente por múltiples intentos fallidos. "
        f"Intenta de nuevo en {cooloff_minutes} minutos."
    )
    form = AuthenticationForm()
    return render(request, 'html/signin.html', {'form': form, 'axes_locked': True}, status=403)

def signup(request):

    if request.method == 'POST':

        form = RegistroUsuarioForm(request.POST)

        if form.is_valid():

            usuario = form.save()
            logger.info(f"👤 PERFIL ACTUALIZADO: Usuario=[{request.user.username}] actualizó sus datos.")
            return redirect('signin')

    else:

        form = RegistroUsuarioForm()

    return render(request, 'html/signup.html', {'form': form})

from django.views.decorators.http import require_POST

@require_POST
def logout_view(request):
    try:
        logout(request)
    except DatabaseError:
        # Si axes u otro signal falla (ej. tabla inexistente), forzar logout manual
        logger.error("Error de BD durante logout, forzando cierre de sesión", exc_info=True)
        request.session.flush()
    return redirect('signin')

@login_required
def lobby(request):
    try:
        usuario = request.user.cuenta_usuario
    except AttributeError:
        # Si el perfil no existe, forzamos login de nuevo
        logout(request)
        return redirect('signin') 

    if usuario.idRolFK and usuario.idRolFK.nombreRol.lower() != "pendiente":
        return redirect('home')

    return render(request, 'html/lobby.html')

@login_required(login_url='signin')
def panelAuditorias(request):
    try:
        # --- CLEANUP AUTOMÁTICO (24H) ---
        from django.utils import timezone
        from datetime import timedelta
        
        tiempo_limite = timezone.now() - timedelta(hours=24)
        # Eliminamos auditorías "En curso" (estado=True) que sean más viejas de 24 horas
        Auditoria.objects.filter(estado=True, fechaHora__lt=tiempo_limite).delete()
        
        usuario = Usuario.objects.select_related('idRolFK', 'idEmpleadoFK__idTiendaFK').get(user=request.user)
        rol_lower = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else "sin_rol"
        
        tiendas_disponibles = []
        permitir_seleccion = False 
        
        # Log de acceso al panel
        # logger.info(f"🔍 ACCESO PANEL: Usuario=[{usuario.nombreUsuario}] Rol=[{rol_lower}]") # Opcional, ya lo hace el middleware. 
        
        roles_multi_tienda = ["gerente de área", "gerente regional", "administrador"]

        if rol_lower in roles_multi_tienda:
            permitir_seleccion = True
            if rol_lower == "administrador":
                sub_tiendas = Tienda.objects.all().order_by('codigoTienda')
            else:
                sub_tiendas = Tienda.objects.filter(idGerenteFK__idJefeFK=usuario).order_by('codigoTienda')
            
            for t in sub_tiendas:
                tiendas_disponibles.append(t)
                
            if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK:
                if usuario.idEmpleadoFK.idTiendaFK not in tiendas_disponibles:
                    tiendas_disponibles.insert(0, usuario.idEmpleadoFK.idTiendaFK)

        else:
            permitir_seleccion = False
            if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK:
                tiendas_disponibles.append(usuario.idEmpleadoFK.idTiendaFK)

        ids_tiendas = [t.idTiendaPK for t in tiendas_disponibles]
        # Filtramos para no mostrar auditorías vacías o rotas si las hubiera
        historial = Auditoria.objects.filter(
            idTiendaFK__in=ids_tiendas
        ).select_related('idTiendaFK', 'idTipoFK', 'idGerenteFK').order_by('-fechaHora')[:5]

    except Usuario.DoesNotExist:
        messages.error(request, "Usuario no configurado.")
        return redirect('signin')

    tipos_auditoria = TipoAuditoria.objects.all().order_by('nombreTipo')
    
    return render(request, 'html/panel-auditorias.html', {
        'tiendas': tiendas_disponibles,
        'permitir_seleccion': permitir_seleccion,
        'auditorias': historial,
        'usuario_rol': rol_lower,
        'tipos_auditoria': tipos_auditoria,
    })

@login_required(login_url='signin')
def auditoriaResponder(request, pk):
    try:
        auditoria = Auditoria.objects.get(idAuditoriaPK=pk, estado=True)
        detalles_de_esta_auditoria = DetalleAuditoria.objects.filter(idAuditoriaFK=auditoria).select_related('idPreguntaFK','idPreguntaFK__idCategoriaFK').prefetch_related('archivos_adjuntos').order_by('idPreguntaFK__idCategoriaFK__orden', 'idPreguntaFK__orden')
        categorias_agrupadas_dict = {}
        checklist_detalle_pk = None
        for detalle in detalles_de_esta_auditoria:
            if not detalle.idPreguntaFK: continue
            cat = detalle.idPreguntaFK.idCategoriaFK
            cat_key = cat.idCategoriaPK
            if cat_key not in categorias_agrupadas_dict:
                categorias_agrupadas_dict[cat_key] = {'nombre': cat.nombreCategoria, 'orden': cat.orden, 'detalles': []}
            categorias_agrupadas_dict[cat_key]['detalles'].append(detalle)
            # Detectar la pregunta "CheckList Municipal / Legal"
            desc = (detalle.idPreguntaFK.descripcionPregunta or '').lower()
            if 'checklist municipal' in desc or 'check list municipal' in desc:
                checklist_detalle_pk = detalle.idDetallePK
        categorias_lista = sorted(list(categorias_agrupadas_dict.values()), key=lambda x: x['orden'])
    except Auditoria.DoesNotExist:
        messages.error(request, "La auditoría no existe o ya ha sido finalizada.")
        return redirect('panelauditorias')

    context = {
        'auditoria': auditoria,
        'categorias_agrupadas': categorias_lista,
        'checklist_detalle_pk': checklist_detalle_pk,
        'tienda_id_for_checklist': auditoria.idTiendaFK.idTiendaPK if checklist_detalle_pk else None,
    }
    return render(request, 'html/auditoria.html', context)

@method_decorator(login_required, name='dispatch')
class AuditoriaAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated] 

    def get_usuario_y_tienda(self, request, tienda_id_param=None):
        try:
            usuario = Usuario.objects.select_related('idEmpleadoFK__idTiendaFK', 'idRolFK').get(user=request.user)
        except Usuario.DoesNotExist:
            return None, None, "Perfil de usuario no encontrado."

        rol_lower = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else "sin_rol"
        roles_multi_tienda = ["gerente de área", "gerente regional", "administrador"]
        
        tienda_final = None

        if rol_lower in roles_multi_tienda:
            if tienda_id_param:
                try:
                    tienda_final = Tienda.objects.get(pk=tienda_id_param)
                except Tienda.DoesNotExist:
                    return None, None, "Tienda seleccionada no válida."
            else:
                if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK:
                    tienda_final = usuario.idEmpleadoFK.idTiendaFK
                else:
                    return None, None, "Como Gerente de Área, debes seleccionar una tienda obligatoriamente."
        else:
            if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK:
                tienda_final = usuario.idEmpleadoFK.idTiendaFK
            else:
                return None, None, "No tienes una tienda asignada para auditar."

        return usuario, tienda_final, None


    def get(self, request, *args, **kwargs):
        tienda_id = request.query_params.get('tienda_id')
        usuario, tienda, error = self.get_usuario_y_tienda(request, tienda_id)
        
        if error:
            return Response({"mensaje": error}, status=status.HTTP_404_NOT_FOUND)

        auditoria_activa = Auditoria.objects.filter(idTiendaFK=tienda, estado=True).first()

        # REGLA DE NEGOCIO: Verificar expiración
        if auditoria_activa:
            expirada = check_and_expire_audit(auditoria_activa)
            if expirada:
                auditoria_activa = None # Ya no la consideramos activa

        if auditoria_activa:
            return Response({'id': auditoria_activa.idAuditoriaPK, 'mensaje': 'Continuando auditoría activa.'}, status=status.HTTP_200_OK)
        else:
            return Response({"mensaje": "No hay auditoría activa."}, status=status.HTTP_404_NOT_FOUND)


    def post(self, request, *args, **kwargs):
        tienda_id = request.data.get('idTiendaFK')
        usuario, tienda_asignada, error = self.get_usuario_y_tienda(request, tienda_id)
        
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)

        try:
            tipo_id = request.data.get('idTipoFK')
            if not tipo_id:
                return Response({"error": "Debe seleccionar un tipo de auditoría."}, status=status.HTTP_400_BAD_REQUEST)
                
            tipo_auditoria = TipoAuditoria.objects.get(pk=tipo_id)
            
        except TipoAuditoria.DoesNotExist:
            return Response({"error": "El tipo de auditoría seleccionado no existe."}, status=status.HTTP_404_NOT_FOUND)
            
        except Exception as e:
            logger.error(f"Error creando auditoría: {e}")
            return Response({"error": "Error interno del servidor."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # 🛑 REGLA DE NEGOCIO: UNA SOLA AUDITORÍA ACTIVA
        auditoria_existente = Auditoria.objects.filter(idTiendaFK=tienda_asignada, estado=True).first()
        if auditoria_existente:
            # Si existe, verificamos si ya expiró
            expirada = check_and_expire_audit(auditoria_existente)
            
            if not expirada:
                # Si sigue vigente, BLOQUEAMOS la creación
                return Response({
                    "error": "Ya existe una auditoría en curso para esta tienda. Debe finalizarla o cancelarla antes de iniciar otra."
                }, status=status.HTTP_400_BAD_REQUEST)
            # Si expiró, la función la cerró, así que podemos proceder a crear la nueva.

        data = request.data.copy()
        
        # 🛑 INICIO DE TRANSACCIÓN ATÓMICA
        try:
            with transaction.atomic():
                
                # 1. Crear Auditoría
                auditoria = Auditoria.objects.create(
                    idGerenteFK=usuario,
                    idTiendaFK=tienda_asignada,
                    idTipoFK=tipo_auditoria,
                    observaciones=data.get('observaciones', '')
                )
                
                # 2. Verificar Preguntas Existentes (Anti-Duplicados)
                cant_preguntas_existentes = DetalleAuditoria.objects.filter(idAuditoriaFK=auditoria).count()
                
                if cant_preguntas_existentes > 0:
                    logger.debug(f"{cant_preguntas_existentes} preguntas ya existen. Saltando creación manual.")
                else:
                    logger.debug("Creando preguntas manualmente...")
                    preguntas = settings.PREGUNTAS_CACHE if hasattr(settings, 'PREGUNTAS_CACHE') else None
                    if not preguntas:
                        from .models import Pregunta
                        # FIX: Filtrar preguntas según el Tipo de Auditoría seleccionado
                        preguntas = Pregunta.objects.filter(
                            estado=True, 
                            idCategoriaFK__idTipoAuditoriaFK=tipo_auditoria
                        )
                    
                    detalles_a_crear = [
                        DetalleAuditoria(
                            idAuditoriaFK=auditoria,
                            idPreguntaFK=p,
                            # 🛑 FIX: Usamos 0 (entero) en lugar de None para evitar error NOT NULL
                            # El 0 representará "Sin responder"
                            verificacion=0 
                        ) for p in preguntas
                    ]
                    
                    DetalleAuditoria.objects.bulk_create(detalles_a_crear, ignore_conflicts=True)

                logger.info(f"📝 AUDITORÍA CREADA: ID=[{auditoria.idAuditoriaPK}] Tienda=[{auditoria.idTiendaFK.codigoTienda}] por Usuario=[{request.user.username}]")
                return Response({
                    "id": auditoria.idAuditoriaPK, 
                    "mensaje": f"Auditoría iniciada en {tienda_asignada.codigoTienda}."
                }, status=status.HTTP_201_CREATED)

        except Exception as e:
            logger.error(f"Error creando auditoría: {e}")
            return Response({"error": "Error interno al iniciar la auditoría."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

@method_decorator(login_required, name='dispatch')
class AuditoriaFinalizarAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        try:
            auditoria = Auditoria.objects.get(pk=pk)

            # Validar jurisdicción
            tiendas = get_tiendas_jurisdiccion(request.user)
            if auditoria.idTiendaFK_id not in tiendas:
                return Response({"error": "Sin permiso."}, status=status.HTTP_403_FORBIDDEN)

            if not auditoria.estado:
                return Response(
                    {"error": "Esta auditoría ya fue finalizada anteriormente."}, 
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Validar que todas las preguntas hayan sido respondidas (verificacion != 0)
            if DetalleAuditoria.objects.filter(idAuditoriaFK=auditoria, verificacion=0).exists():
                 return Response(
                    {"error": "Faltan responder preguntas. Complete el cuestionario antes de finalizar."}, 
                    status=status.HTTP_400_BAD_REQUEST
                )
                
        except Auditoria.DoesNotExist:
            return Response({"error": "La auditoría no existe."}, status=status.HTTP_404_NOT_FOUND)

        try:
            with transaction.atomic():
                detalles = DetalleAuditoria.objects.filter(idAuditoriaFK=auditoria).select_related('idPreguntaFK').prefetch_related('archivos_adjuntos', 'checklist_respuestas', 'checklist_respuestas__idChecklistItemFK', 'checklist_respuestas__evidencias_checklist')

                # Recalcular checklist municipal antes de validar
                for detalle in detalles:
                    if not detalle.idPreguntaFK:
                        continue
                    desc = (detalle.idPreguntaFK.descripcionPregunta or '').lower()
                    if 'checklist municipal' in desc or 'check list municipal' in desc:
                        respuestas_cl = detalle.checklist_respuestas.all()
                        if respuestas_cl.exists():
                            # Validar evidencias e items de fecha (excluir "No Aplica")
                            for resp in respuestas_cl:
                                if resp.cumple is None:  # No Aplica — se salta validación
                                    continue
                                item = resp.idChecklistItemFK
                                if item.requiereEvidencia and not resp.evidencias_checklist.exists():
                                    raise ValidationError({"error": f"Falta evidencia en checklist: {item.descripcion}"})
                                if item.requiereFecha and not resp.fecha:
                                    raise ValidationError({"error": f"Falta fecha en checklist: {item.descripcion}"})
                            # Recalcular padre (No Aplica no cuenta como fallo)
                            respuestas_aplicables = [r for r in respuestas_cl if r.cumple is not None]
                            todas_cumplen = all(r.cumple for r in respuestas_aplicables) if respuestas_aplicables else True
                            detalle.verificacion = 1 if todas_cumplen else 2
                            detalle.save(update_fields=['verificacion'])

                # Validación estricta de modelo
                for detalle in detalles:
                    try:
                        detalle.full_clean()
                    except ValidationError as e:
                        logger.warning(f"Error validación detalle {detalle.idDetallePK}: {e}")
                        raise ValidationError(f"Error en pregunta '{detalle.idPreguntaFK.descripcionPregunta}': {e.message_dict if hasattr(e, 'message_dict') else e}")

                    requiere_foto = detalle.idPreguntaFK.requiereEvidencia
                    try: estado = int(detalle.verificacion) if detalle.verificacion else 0
                    except (ValueError, TypeError): estado = 0

                    # Para la pregunta checklist municipal, la evidencia esta en los sub-items
                    desc_check = (detalle.idPreguntaFK.descripcionPregunta or '').lower()
                    es_checklist = 'checklist municipal' in desc_check or 'check list municipal' in desc_check

                    if requiere_foto and estado != 3 and not es_checklist:
                        if not detalle.archivos_adjuntos.exists():
                             raise ValidationError({"error": f"Falta foto en: {detalle.idPreguntaFK.descripcionPregunta}"})
                
                total_no_cumple = detalles.filter(verificacion=2).count()
                es_tolerancia_cero = auditoria.idTipoFK.nombreTipo.upper() == "TOLERANCIA CERO"
                if es_tolerancia_cero:
                    puntaje = 0.00 if total_no_cumple > 0 else 100.00
                else:
                    total_cumple = detalles.filter(verificacion=1).count()
                    total = total_cumple + total_no_cumple
                    puntaje = round((total_cumple/total)*100, 2) if total > 0 else 100.00

                Auditoria.objects.filter(pk=pk).update(resultado=puntaje, estado=False)
            
            return Response({"id": auditoria.idAuditoriaPK, "resultado_final": puntaje, "tipo_auditoria": auditoria.idTipoFK.nombreTipo, "mensaje": "Finalizada"}, status=status.HTTP_200_OK)
        except ValidationError as e:
            return Response(e.message_dict if hasattr(e, 'message_dict') else {"error": "Error de validación."}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logger.error(f"Error finalizando auditoría: {e}")
            return Response({"error": "Error interno del servidor."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class EvidenciaCreateAPIView(generics.CreateAPIView):
    queryset = Evidencia.objects.all()
    serializer_class = EvidenciaSerializer
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = (MultiPartParser, FormParser)

    def perform_create(self, serializer):
        detalle = serializer.validated_data.get('idDetalleFK')
        tiendas = get_tiendas_jurisdiccion(self.request.user)
        if detalle.idAuditoriaFK.idTiendaFK_id not in tiendas:
            raise permissions.PermissionDenied("No tienes permiso sobre esta auditoría.")
        serializer.save()

class DetalleAuditoriaAPIView(generics.RetrieveUpdateAPIView):
    serializer_class = DetalleAuditoriaSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        tiendas = get_tiendas_jurisdiccion(self.request.user)
        return DetalleAuditoria.objects.filter(
            idAuditoriaFK__idTiendaFK__in=tiendas
        )


# ============================================================
# CHECKLIST MUNICIPAL - API VIEWS
# ============================================================

@method_decorator(login_required, name='dispatch')
class ChecklistRespuestaListAPIView(APIView):
    """
    GET /api/checklist/<detalle_pk>/
    Lista (o crea lazy) las respuestas del checklist para un DetalleAuditoria padre.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, detalle_pk):
        detalle = get_object_or_404(DetalleAuditoria, pk=detalle_pk)

        # Validar jurisdicción
        tiendas = get_tiendas_jurisdiccion(request.user)
        if detalle.idAuditoriaFK.idTiendaFK_id not in tiendas:
            return Response({"error": "Sin permiso."}, status=status.HTTP_403_FORBIDDEN)

        # Lazy-create: crear respuestas faltantes a partir de items activos
        items_activos = ChecklistItem.objects.filter(estado=True).order_by('orden')
        items_existentes = set(
            detalle.checklist_respuestas.values_list('idChecklistItemFK_id', flat=True)
        )
        items_faltantes = [i for i in items_activos if i.pk not in items_existentes]
        if items_faltantes:
            ChecklistRespuesta.objects.bulk_create([
                ChecklistRespuesta(
                    idDetalleFK=detalle,
                    idChecklistItemFK=item,
                    cumple=False,
                )
                for item in items_faltantes
            ], ignore_conflicts=True)

        respuestas = ChecklistRespuesta.objects.filter(
            idDetalleFK=detalle
        ).select_related('idChecklistItemFK').prefetch_related(
            'evidencias_checklist'
        ).order_by('idChecklistItemFK__orden')

        serializer = ChecklistRespuestaSerializer(respuestas, many=True)
        return Response(serializer.data)


@method_decorator(login_required, name='dispatch')
class ChecklistRespuestaUpdateAPIView(APIView):
    """
    PATCH /api/checklist/respuesta/<pk>/
    Actualiza cumple, fecha, observacion de una ChecklistRespuesta.
    Auto-valida fechas y recalcula el estado del padre.
    """
    permission_classes = [permissions.IsAuthenticated]

    def patch(self, request, pk):
        respuesta = get_object_or_404(
            ChecklistRespuesta.objects.select_related('idChecklistItemFK', 'idDetalleFK__idAuditoriaFK'),
            pk=pk
        )

        # Validar jurisdicción
        tiendas = get_tiendas_jurisdiccion(request.user)
        if respuesta.idDetalleFK.idAuditoriaFK.idTiendaFK_id not in tiendas:
            return Response({"error": "Sin permiso."}, status=status.HTTP_403_FORBIDDEN)

        item = respuesta.idChecklistItemFK

        # Actualizar campos enviados
        if 'cumple' in request.data:
            respuesta.cumple = request.data['cumple']
        if 'fecha' in request.data:
            respuesta.fecha = request.data['fecha'] or None
        if 'observacion' in request.data:
            respuesta.observacion = request.data['observacion']

        # Auto-validacion para items tipo 'fecha'
        if item.tipo == 'fecha' and respuesta.fecha and item.diasValidezFecha:
            from datetime import date as date_class
            fecha_val = respuesta.fecha
            if isinstance(fecha_val, str):
                fecha_val = date_class.fromisoformat(fecha_val)
            dias_transcurridos = (date.today() - fecha_val).days
            respuesta.cumple = dias_transcurridos <= item.diasValidezFecha

        respuesta.save()

        # Recalcular verificacion del padre
        self._recalcular_padre(respuesta.idDetalleFK)

        serializer = ChecklistRespuestaSerializer(respuesta)
        return Response(serializer.data)

    def _recalcular_padre(self, detalle):
        """Si TODAS las respuestas cumple=True -> padre verificacion=1, sino -> 2"""
        todas = detalle.checklist_respuestas.all()
        todas_cumplen = todas.exists() and all(r.cumple for r in todas)
        nueva_verificacion = 1 if todas_cumplen else 2
        if detalle.verificacion != nueva_verificacion:
            detalle.verificacion = nueva_verificacion
            detalle.save(update_fields=['verificacion'])


@method_decorator(login_required, name='dispatch')
class EvidenciaChecklistCreateAPIView(generics.CreateAPIView):
    """
    POST /api/checklist/evidencia/
    Upload de archivo de evidencia para un item del checklist.
    """
    queryset = EvidenciaChecklist.objects.all()
    serializer_class = EvidenciaChecklistSerializer
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = (MultiPartParser, FormParser)

    def perform_create(self, serializer):
        respuesta = serializer.validated_data.get('idChecklistRespuestaFK')
        tiendas = get_tiendas_jurisdiccion(self.request.user)
        if respuesta.idDetalleFK.idAuditoriaFK.idTiendaFK_id not in tiendas:
            raise permissions.PermissionDenied("No tienes permiso sobre esta auditoría.")
        serializer.save()


@method_decorator(login_required, name='dispatch')
class CarnetsByTiendaAPIView(APIView):
    """
    GET /api/carnets/tienda/<tienda_pk>/
    Lista empleados de la tienda con estado de carnet para el checklist.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, tienda_pk):
        # Validar que el usuario tiene jurisdicción sobre esta tienda
        tiendas_permitidas = get_tiendas_jurisdiccion(request.user)
        if tienda_pk not in tiendas_permitidas:
            return Response({"error": "Sin permiso sobre esta tienda."}, status=status.HTTP_403_FORBIDDEN)

        tienda = get_object_or_404(Tienda, pk=tienda_pk)
        empleados = Empleado.objects.filter(
            idTiendaFK=tienda, estado=True
        ).select_related('documento_carnet')

        resultados = []
        todos_vigentes = True
        hoy = date.today()

        for emp in empleados:
            carnet = getattr(emp, 'documento_carnet', None)
            if carnet and carnet.fechaVencimiento:
                vigente = carnet.fechaVencimiento >= hoy
            else:
                vigente = False

            if not vigente:
                todos_vigentes = False

            resultados.append({
                'idEmpleadoPK': emp.idEmpleadoPK,
                'nombre': f"{emp.nombres.split()[0]} {emp.apellidosPater}",
                'cargo': emp.cargo,
                'tiene_carnet': carnet is not None,
                'carnet_id': carnet.idCarnetPK if carnet else None,
                'fecha_vencimiento': str(carnet.fechaVencimiento) if carnet and carnet.fechaVencimiento else None,
                'vigente': vigente,
            })

        # Ordenar: sin carnet primero, luego vencidos, luego por vencer (fecha ascendente)
        resultados.sort(key=lambda e: (
            e['vigente'],                                           # False (no vigente) antes que True
            0 if not e['tiene_carnet'] else 1,                      # Sin carnet primero entre no vigentes
            e['fecha_vencimiento'] or '0000-00-00',                 # Por fecha ascendente
        ))

        return Response({
            'empleados': resultados,
            'todos_vigentes': todos_vigentes,
        })


@login_required(login_url='signin')
def historialAuditorias(request):
    
    # --- PASO 1: OBTENER USUARIO Y ROL ---
    try:
        # Cargamos el usuario y su rol/tienda en una sola consulta
        usuario = Usuario.objects.select_related(
            'idRolFK', 
            'idEmpleadoFK__idTiendaFK'
        ).get(user=request.user)
        
        rol_nombre = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else None
        
    except Usuario.DoesNotExist:
        messages.error(request, "Tu perfil de usuario no existe.")
        return redirect('signin')
    except AttributeError:
        messages.error(request, "Tu perfil no está configurado (Falta Empleado o Tienda).")
        return redirect('home')

    
    # --- PASO 2: DETERMINAR TIENDAS PERMITIDAS (JURISDICCIÓN) ---
    
    
    tiendas_permitidas_ids = set() # Usamos un 'set' para evitar duplicados

    if rol_nombre in ["gerente de tienda", "asistente gerencial"]:
        # Lógica para Gerente de Tienda: Solo su tienda asignada
        if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK:
            tienda_propia_id = usuario.idEmpleadoFK.idTiendaFK.idTiendaPK
            tiendas_permitidas_ids.add(tienda_propia_id)
            logger.debug(f"Acceso Gte. Tienda. Tienda: {tienda_propia_id}")
        else:
            messages.warning(request, "No tienes una tienda asignada en tu perfil de empleado.")
            
    elif rol_nombre in ["gerente de área", "gerente regional"]:
        # Lógica para Gerente de Área/Regional: Tiendas de sus subordinados
        # (Donde el Gerente de Tienda tiene a 'usuario' como 'idJefeFK')
        tiendas_subordinadas = Tienda.objects.filter(
            idGerenteFK__idJefeFK=usuario
        ).values_list('idTiendaPK', flat=True)
        
        tiendas_permitidas_ids.update(tiendas_subordinadas)
        logger.debug(f"Acceso Gte. Área. Tiendas: {list(tiendas_permitidas_ids)}")

    elif rol_nombre == "administrador":
        # Lógica para Admin: Ver todo
        tiendas_permitidas_ids.update(
            Tienda.objects.values_list('idTiendaPK', flat=True)
        )
        logger.debug("Acceso Administrador. Todas las tiendas.")
        
    # Si el usuario tiene otro rol (ej. "Pendiente"), la lista quedará vacía y no verá nada.

    
    # --- PASO 3: FILTRAR AUDITORÍAS BASADO EN LA JURISDICCIÓN ---
    
    # Solo mostramos auditorías cerradas (estado=False) Y que tengan resultado
    auditorias_historial = Auditoria.objects.filter(
        idTiendaFK__in=list(tiendas_permitidas_ids), #  Filtro de seguridad
        estado=False, 
        resultado__isnull=False 
    ).select_related(
        'idTiendaFK', 'idTipoFK', 'idGerenteFK' # Optimizamos la carga
    )
    # Sort
    auditorias_historial = auditorias_historial.order_by('-fechaHora')

    # --- PAGINACIÓN ---
    from django.core.paginator import Paginator
    paginator = Paginator(auditorias_historial, 10) # 10 por página
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    # --- AJAX (Ver más) ---
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return render(request, 'html/partials/auditoria_rows.html', {
            'auditorias': page_obj
        })

    # Obtener códigos de tienda en lugar de PKs
    tiendas_codigos = list(
        Tienda.objects.filter(idTiendaPK__in=tiendas_permitidas_ids)
        .values_list('codigoTienda', flat=True)
    )

    return render(request, 'html/historial-auditorias.html', {
        'auditorias': page_obj,
        'tiendas_codigos': tiendas_codigos,
        'total_pages': paginator.num_pages
    })

@login_required
def generar_reporte_pdf(request, pk):
    try:
        # Carga optimizada
        auditoria = get_object_or_404(
            Auditoria.objects.select_related(
                'idTiendaFK',
                'idTiendaFK__idGerenteFK',
                'idTiendaFK__idGerenteFK__idJefeFK',
                'idTiendaFK__idGerenteFK__idJefeFK__idEmpleadoFK',
                'idGerenteFK',
                'idGerenteFK__idEmpleadoFK',
                'idTipoFK'
            ),
            pk=pk,
            resultado__isnull=False
        )

        # --- Si ya existe el PDF con URL válida, descargarlo y servirlo ---
        if auditoria.rutaArchivo and auditoria.rutaArchivo.startswith('http') and '/reportes/20' in auditoria.rutaArchivo:
            try:
                import urllib.request
                pdf_remote = urllib.request.urlopen(auditoria.rutaArchivo, timeout=15)
                pdf_bytes_cached = pdf_remote.read()
                response = HttpResponse(pdf_bytes_cached, content_type='application/pdf')
                response['Content-Disposition'] = f'attachment; filename="Reporte_{pk}.pdf"'
                return response
            except Exception:
                # Si falla la descarga desde Cloudinary, regenerar el PDF
                pass

        # --- Generar el PDF por primera vez ---

        # Detectar tipo de auditoría para lógica visual
        es_tolerancia_cero = auditoria.idTipoFK.nombreTipo.upper() == "TOLERANCIA CERO"

        # 1.1. LÓGICA DE ROLES

        # Encargado de Turno (Quien hizo la auditoría)
        creador_auditoria_usuario = auditoria.idGerenteFK
        empleado_creador = creador_auditoria_usuario.idEmpleadoFK
        if empleado_creador:
            encargado_turno = f"{empleado_creador.nombres} {empleado_creador.apellidosPater}"
        else:
            encargado_turno = creador_auditoria_usuario.nombreUsuario

        # Gerente de Área (Jefe del Gerente de Tienda)
        gerente_tienda_usuario = auditoria.idTiendaFK.idGerenteFK
        if gerente_tienda_usuario:
            gerente_area_usuario = gerente_tienda_usuario.idJefeFK
            if gerente_area_usuario:
                empleado_gerente_area = gerente_area_usuario.idEmpleadoFK
                if empleado_gerente_area:
                    gerente_area_nombre = f"{empleado_gerente_area.nombres} {empleado_gerente_area.apellidosPater}"
                else:
                    gerente_area_nombre = gerente_area_usuario.nombreUsuario
            else:
                gerente_area_nombre = "NO ASIGNADO"
        else:
            gerente_area_nombre = "TIENDA SIN GERENTE"

        # 1.2. OBTENER DETALLES
        detalles_de_esta_auditoria = DetalleAuditoria.objects.filter(
            idAuditoriaFK=auditoria
        ).select_related(
            'idPreguntaFK', 'idPreguntaFK__idCategoriaFK'
        ).prefetch_related(
            'archivos_adjuntos',
            'checklist_respuestas',
            'checklist_respuestas__idChecklistItemFK',
            'checklist_respuestas__evidencias_checklist',
        ).order_by(
            'idPreguntaFK__idCategoriaFK__orden', 'idPreguntaFK__orden'
        )

        # Detectar la pregunta checklist municipal para el PDF
        checklist_detalle_pk_pdf = None
        for d in detalles_de_esta_auditoria:
            if d.idPreguntaFK:
                desc = d.idPreguntaFK.descripcionPregunta.lower()
                if 'checklist municipal' in desc or 'check list municipal' in desc:
                    checklist_detalle_pk_pdf = d.idDetallePK
                    break

        categorias_agrupadas_dict = {}
        total_cumple = 0
        total_no_cumple = 0
        total_na = 0

        for detalle in detalles_de_esta_auditoria:
            if not detalle.idPreguntaFK: continue

            cat = detalle.idPreguntaFK.idCategoriaFK
            cat_key = cat.idCategoriaPK

            # --- CONTEO GLOBAL ---
            if detalle.verificacion == 1: total_cumple += 1
            elif detalle.verificacion == 2: total_no_cumple += 1
            elif detalle.verificacion == 3: total_na += 1

            if cat_key not in categorias_agrupadas_dict:
                categorias_agrupadas_dict[cat_key] = {
                    'nombre': cat.nombreCategoria,
                    'orden': cat.orden,
                    'cumple_count': 0, 'no_cumple_count': 0, 'na_count': 0,
                    'detalles': []
                }

            if detalle.verificacion == 1: categorias_agrupadas_dict[cat_key]['cumple_count'] += 1
            elif detalle.verificacion == 2: categorias_agrupadas_dict[cat_key]['no_cumple_count'] += 1
            elif detalle.verificacion == 3: categorias_agrupadas_dict[cat_key]['na_count'] += 1

            categorias_agrupadas_dict[cat_key]['detalles'].append(detalle)

        categorias_lista = sorted(list(categorias_agrupadas_dict.values()), key=lambda x: x['orden'])

        # CÁLCULO VISUAL POR CATEGORÍA
        for cat in categorias_lista:
            total_evaluables = cat['cumple_count'] + cat['no_cumple_count']

            if es_tolerancia_cero:
                if cat['no_cumple_count'] > 0:
                    cat['porcentaje'] = 0
                else:
                    cat['porcentaje'] = 100
            else:
                if total_evaluables > 0:
                    cat['porcentaje'] = round((cat['cumple_count'] / total_evaluables) * 100)
                else:
                    cat['porcentaje'] = 100

        # --- 2. CONTEXTO PARA PDF ---
        context = {
            'auditoria': auditoria,
            'gerente_area_nombre': gerente_area_nombre,
            'encargado_turno': encargado_turno,
            'fecha_evaluacion': auditoria.fechaHora,
            'categorias_agrupadas': categorias_lista,
            'detalles_auditoria': detalles_de_esta_auditoria,
            'total_cumple': total_cumple,
            'total_no_cumple': total_no_cumple,
            'total_na': total_na,
            'resultado_global': auditoria.resultado,
            'request': request,
            'es_tolerancia_cero': es_tolerancia_cero,
            'checklist_detalle_pk_pdf': checklist_detalle_pk_pdf,
        }

        # --- 3. GENERAR PDF ---
        html_content = render_to_string('html/reporte_auditoria.html', context)
        pdf_bytes = HTML(string=html_content, base_url=request.build_absolute_uri()).write_pdf(
            optimize_size=('fonts', 'images'),
        )

        logger.info(f"PDF auditoría {pk} generado: {len(pdf_bytes)} bytes ({len(pdf_bytes) / 1024 / 1024:.1f} MB)")

        # --- 4. SUBIR A CLOUDINARY ---
        CLOUDINARY_MAX_SIZE = 10 * 1024 * 1024  # 10 MB

        tienda = auditoria.idTiendaFK
        from .utils import get_tienda_path_components
        marca, codigo = get_tienda_path_components(tienda)
        ahora = datetime.now()
        public_id = f"{marca}/{codigo}/reportes/{ahora.year}/{ahora.month:02d}/Reporte_Auditoria_{pk}.pdf"

        import io
        from django.conf import settings as app_settings
        cloud_name = getattr(app_settings, 'CLOUDINARY_CLOUD_NAME', None)

        if cloud_name and cloud_name != 'dummy':
            if len(pdf_bytes) <= CLOUDINARY_MAX_SIZE:
                import cloudinary.uploader
                result = cloudinary.uploader.upload(
                    io.BytesIO(pdf_bytes),
                    resource_type='raw',
                    public_id=public_id,
                    overwrite=True,
                )
                url_publica = result['secure_url']
                Auditoria.objects.filter(pk=pk).update(rutaArchivo=url_publica)
            else:
                logger.warning(
                    f"PDF auditoría {pk} excede límite de Cloudinary "
                    f"({len(pdf_bytes) / 1024 / 1024:.1f} MB > 10 MB). "
                    f"Se sirve sin cache."
                )
        else:
            # Desarrollo local: usar FileSystem
            default_storage.save(public_id, ContentFile(pdf_bytes))
            url_publica = request.build_absolute_uri(f'{app_settings.MEDIA_URL}{public_id}')
            Auditoria.objects.filter(pk=pk).update(rutaArchivo=url_publica)

        response = HttpResponse(pdf_bytes, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="Reporte_{pk}.pdf"'
        return response

    except Exception as e:
        logger.error(f"Error generando PDF para auditoría {pk}: {e}")
        return redirect('panelauditorias')
      
@method_decorator(login_required, name='dispatch')
class AuditoriaCancelarAPIView(APIView):
    """
    Permite cancelar (eliminar) una auditoría en curso.
    """
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request, pk, format=None):
        try:
            auditoria = Auditoria.objects.get(pk=pk)

            if not auditoria.estado:
                return Response(
                    {"error": "Esta auditoría ya fue finalizada o cerrada anteriormente."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Validar Permisos
            es_propietario = auditoria.idGerenteFK.user == request.user

            tiene_permiso_jerarquico = False
            if hasattr(request.user, 'cuenta_usuario'):
                rol_nombre = request.user.cuenta_usuario.idRolFK.nombreRol.lower()
                if rol_nombre in ['administrador', 'gerente regional', 'gerente de área']:
                    tiene_permiso_jerarquico = True

            if not es_propietario and not tiene_permiso_jerarquico:
                return Response({"error": "No tienes permiso para cancelar esta auditoría."}, status=status.HTTP_403_FORBIDDEN)

            logger.info(f"Auditoría {pk} cancelada por {request.user.username}")
            auditoria.delete()
            return Response(status=status.HTTP_204_NO_CONTENT)

        except Auditoria.DoesNotExist:
            return Response({"error": "La auditoría no existe."}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            logger.error(f"Error cancelando auditoría {pk}: {e}")
            return Response({"error": "Error interno del servidor."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

@login_required(login_url='signin')
def panelAprobacion(request):
    try:
        # 1. Obtener Usuario y sus Relaciones (Rol y Permisos) en una sola consulta
        # Esto asegura que usuario.tiene_permiso() funcione sin consultas N+1
        usuario = Usuario.objects.select_related('idRolFK').get(user=request.user)
        
        # 2. Definir la Condición de Acceso
        es_administrador = usuario.idRolFK.nombreRol.lower() == "administrador"
        puede_activar = usuario.tiene_permiso('usuario_editar')
        
    except Usuario.DoesNotExist:
        messages.error(request, "Tu perfil de usuario no existe.")
        return redirect('logout') 

    # 🛑 3. VERIFICACIÓN DE PERMISOS (Punto de Control) 🛑
    if not (puede_activar or es_administrador):
        messages.error(request, "No tienes permiso para acceder al panel de aprobación de usuarios.")
        return redirect('home') # Redirige al Home si falla el permiso

    # 4. Obtener Usuarios Pendientes
    usuarios_pendientes = Usuario.objects.filter(
        estado=False
    ).select_related('idRolFK', 'idEmpleadoFK').order_by('idUsuarioPK')
    
    # 5. Renderizar el panel
    return render(request, 'html/panel-aprobacion.html', {
        'usuarios_pendientes': usuarios_pendientes,
    })

class UsuarioEstadoUpdateAPIView(generics.UpdateAPIView):
    """
    Permite al administrador/gerente de área actualizar el campo 'estado'
    de un Usuario (para activación/desactivación).
    Endpoint: PATCH /api/usuarios/{pk}/
    """
    queryset = Usuario.objects.all()
    serializer_class = UsuarioEstadoSerializer
    permission_classes = [permissions.IsAuthenticated]

    def update(self, request, *args, **kwargs):
        try:
            solicitante = Usuario.objects.select_related('idRolFK').get(user=request.user)
            es_admin = solicitante.idRolFK.nombreRol.lower() == "administrador"
            puede_editar = solicitante.tiene_permiso('usuario_editar')
            if not es_admin and not puede_editar:
                return Response({"error": "Sin permiso."}, status=status.HTTP_403_FORBIDDEN)
        except Usuario.DoesNotExist:
            return Response({"error": "Sin permiso."}, status=status.HTTP_403_FORBIDDEN)

        # Validar jurisdicción: solo admins pueden editar cualquier usuario,
        # los demás solo pueden editar usuarios de sus tiendas
        if not es_admin:
            usuario_objetivo = self.get_object()
            tiendas_permitidas = get_tiendas_jurisdiccion(request.user)
            tienda_objetivo = getattr(usuario_objetivo.idEmpleadoFK, 'idTiendaFK_id', None) if usuario_objetivo.idEmpleadoFK else None

            # Si el usuario objetivo tiene tienda asignada, verificar que esté en jurisdicción.
            # Si no tiene tienda (ej: usuario pendiente sin empleado), verificar que el
            # objetivo sea subordinado directo (idJefeFK) del solicitante.
            if tienda_objetivo is not None:
                if tienda_objetivo not in tiendas_permitidas:
                    return Response({"error": "Sin permiso sobre este usuario."}, status=status.HTTP_403_FORBIDDEN)
            else:
                es_subordinado = usuario_objetivo.idJefeFK_id == solicitante.idUsuarioPK if usuario_objetivo.idJefeFK_id else False
                if not es_subordinado:
                    return Response({"error": "Sin permiso sobre este usuario."}, status=status.HTTP_403_FORBIDDEN)

        return super().update(request, *args, **kwargs)

@login_required(login_url='signin')
def panelCarnets(request):
    
    tiendas_ids_jurisdiccion = set() # Set para IDs únicos de tiendas
    
    try:
        # 1. Obtener Usuario, Rol, y Tienda Propia
        usuario = Usuario.objects.select_related('idRolFK', 'idEmpleadoFK__idTiendaFK').get(user=request.user)
        rol_lower = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else None
        
        # 2. LÓGICA DE JURISDICCIÓN (Quién ve qué)
        
        # Agrega la tienda propia del usuario (si aplica)
        if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK:
            tiendas_ids_jurisdiccion.add(usuario.idEmpleadoFK.idTiendaFK.idTiendaPK)

        # Agregar tiendas de subordinados (Gerente de Área/Regional)
        if rol_lower in ["gerente de área", "gerente regional"]:
            # Filtra todas las Tiendas cuyo Gerente (idGerenteFK) reporta a este usuario (idJefeFK)
            subordinate_stores_ids = Tienda.objects.filter(
                idGerenteFK__idJefeFK=usuario 
            ).values_list('idTiendaPK', flat=True)
            
            tiendas_ids_jurisdiccion.update(subordinate_stores_ids)
        
        elif rol_lower == "administrador":
            # Admin ve todas las tiendas
            tiendas_ids_jurisdiccion.update(
                Tienda.objects.values_list('idTiendaPK', flat=True)
            )

    except Usuario.DoesNotExist:
        messages.error(request, "Tu perfil de usuario no existe.")
        return redirect('signin')
        
    except AttributeError:
        messages.error(request, "Tu perfil no está asociado correctamente a una tienda para gestionar carnets.")
        return redirect('home')

    # 3. Verificación Final de Jurisdicción (Si la lista está vacía, redirige)
    tiendas_ids_list = list(tiendas_ids_jurisdiccion)
    if not tiendas_ids_list:
        messages.warning(request, "No hay tiendas bajo tu jurisdicción para gestionar carnets.")
        return redirect('home')
    
    # 4. CONSULTAS DE DATOS (Se mantienen correctas)
    carnets_vigentes = Carnet.objects.filter(
        idEmpleadoFK__idTiendaFK__idTiendaPK__in=tiendas_ids_list,
        idEmpleadoFK__estado=True,
        fechaVencimiento__gte=date.today()
    ).select_related('idEmpleadoFK', 'idEmpleadoFK__idTiendaFK').order_by('fechaVencimiento')

    empleados_con_carnet_vigente_ids = Carnet.objects.filter(
        idEmpleadoFK__idTiendaFK__idTiendaPK__in=tiendas_ids_list,
        idEmpleadoFK__estado=True,
        fechaVencimiento__gte=date.today()
    ).values_list('idEmpleadoFK_id', flat=True).distinct()

    empleados_faltantes = Empleado.objects.filter(
        idTiendaFK_id__in=tiendas_ids_list,
        estado=True
    ).exclude(
        idEmpleadoPK__in=empleados_con_carnet_vigente_ids
    ).select_related('idTiendaFK', 'documento_carnet').order_by('nombres')


    # -------------------------------------------------------------------
    # 5. AGRUPAMIENTO DE DATOS POR TIENDA
    # -------------------------------------------------------------------
    tiendas_por_jurisdiccion = {}

    # 5.1. Inicializar la estructura de cada tienda
    tiendas_instances = Tienda.objects.filter(idTiendaPK__in=tiendas_ids_list).select_related('idMarcaFK')
    for tienda_obj in tiendas_instances:
        tiendas_por_jurisdiccion[tienda_obj.idTiendaPK] = {
            'id': tienda_obj.idTiendaPK,
            'codigo': tienda_obj.codigoTienda,
            'distrito': tienda_obj.distrito,
            'carnets_vigentes': [],
            'empleados_faltantes': [],
            'total_faltantes': 0
        }

    # 5.2. Poblar Carnets Vigentes (Bucle separado y limpio)
    for carnet in carnets_vigentes:
        # Usamos el FK ID de la tienda para una búsqueda eficiente
        store_id = carnet.idEmpleadoFK.idTiendaFK_id 
        if store_id in tiendas_por_jurisdiccion:
            tiendas_por_jurisdiccion[store_id]['carnets_vigentes'].append(carnet)

    # 5.3. Poblar Empleados Faltantes y Totalizar (Bucle separado y limpio)
    for empleado in empleados_faltantes:
        store_id = empleado.idTiendaFK.idTiendaPK
        if store_id in tiendas_por_jurisdiccion:
            tiendas_por_jurisdiccion[store_id]['empleados_faltantes'].append(empleado)
            tiendas_por_jurisdiccion[store_id]['total_faltantes'] += 1
    
    # 5.4. Convertir a lista final
    reporte_final_list = list(tiendas_por_jurisdiccion.values())
    
    # --- 6. RENDERIZAR VISTA ---
    return render(request, 'html/panel-carnets.html', {
        'tiendas_ids': tiendas_ids_list,
        'reporte_tiendas': reporte_final_list,
    })

# Vista para la CREACIÓN (POST)
class CarnetListCreateAPIView(generics.ListCreateAPIView):
    serializer_class = CarnetSerializer
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = (MultiPartParser, FormParser)

    def get_queryset(self):
        tiendas = get_tiendas_jurisdiccion(self.request.user)
        return Carnet.objects.filter(idEmpleadoFK__idTiendaFK__in=tiendas)

    def create(self, request, *args, **kwargs):
        try:
            usuario = Usuario.objects.select_related('idEmpleadoFK').get(user=request.user)
            if not usuario.idEmpleadoFK:
                return Response({"error": "Usuario sin empleado asociado."}, status=status.HTTP_400_BAD_REQUEST)
        except Usuario.DoesNotExist:
            return Response({"error": "Perfil no encontrado."}, status=status.HTTP_400_BAD_REQUEST)

        # Validar que el empleado destino pertenece a la jurisdicción
        empleado_id = request.data.get('idEmpleadoFK')
        if empleado_id:
            tiendas = get_tiendas_jurisdiccion(request.user)
            try:
                emp = Empleado.objects.get(pk=empleado_id)
                if emp.idTiendaFK_id not in tiendas:
                    return Response({"error": "Sin permiso sobre este empleado."}, status=status.HTTP_403_FORBIDDEN)
            except Empleado.DoesNotExist:
                return Response({"error": "Empleado no encontrado."}, status=status.HTTP_404_NOT_FOUND)

        try:
            return super().create(request, *args, **kwargs)
        except ValidationError as e:
            return Response({"error": f"Datos inválidos: {e}"}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logger.error(f"Error creando carnet: {e}")
            return Response({"error": "Error al guardar."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

# Vista para la EDICIÓN/ACTUALIZACIÓN (GET, PUT, PATCH)
class CarnetRetrieveUpdateAPIView(generics.RetrieveUpdateAPIView):
    serializer_class = CarnetSerializer
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = (MultiPartParser, FormParser)

    def get_queryset(self):
        tiendas = get_tiendas_jurisdiccion(self.request.user)
        return Carnet.objects.filter(idEmpleadoFK__idTiendaFK__in=tiendas)

    def update(self, request, *args, **kwargs):
        try: return super().update(request, *args, **kwargs)
        except Exception as e:
            logger.error(f"Error actualizando carnet: {e}")
            return Response({"error": "Error al actualizar."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class CarnetImportExcelAPIView(APIView):
    """
    POST /api/carnets/import-excel/
    Importa carnets desde un archivo Excel (.xlsx).
    Hoja esperada: 'Detallado' (o la primera hoja con columnas DNI + Fecha Expiración).
    Solo crea carnets para empleados en la jurisdicción del usuario que no tengan carnet vigente.
    """
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = (MultiPartParser, FormParser)

    MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB
    MAX_ROWS = 1000

    def post(self, request):
        # Validar rol del usuario (solo gerenciales y admin)
        try:
            usuario = Usuario.objects.select_related('idRolFK').get(user=request.user)
            rol = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else ""
        except Usuario.DoesNotExist:
            return Response({"error": "Perfil no encontrado."}, status=status.HTTP_403_FORBIDDEN)

        from appPH.constantes import ROLES_GERENCIALES
        if rol not in ROLES_GERENCIALES:
            return Response({"error": "No tienes permisos para importar carnets."}, status=status.HTTP_403_FORBIDDEN)

        archivo = request.FILES.get('archivo')
        if not archivo:
            return Response({"error": "No se envió ningún archivo."}, status=status.HTTP_400_BAD_REQUEST)

        # Validar tamaño del archivo
        if archivo.size > self.MAX_FILE_SIZE:
            return Response({"error": "El archivo excede el límite de 5 MB."}, status=status.HTTP_400_BAD_REQUEST)

        # Validar contenido real del archivo (magic bytes ZIP: PK\x03\x04)
        header = archivo.read(4)
        archivo.seek(0)
        if header[:4] != b'PK\x03\x04':
            return Response({"error": "El archivo no es un Excel válido (.xlsx)."}, status=status.HTTP_400_BAD_REQUEST)

        # Validar tamaño descomprimido para prevenir zip bombs
        import zipfile
        try:
            with zipfile.ZipFile(archivo) as zf:
                total_uncompressed = sum(zi.file_size for zi in zf.infolist())
                if total_uncompressed > 50 * 1024 * 1024:  # 50 MB límite descomprimido
                    return Response({"error": "El archivo excede el tamaño descomprimido permitido."}, status=status.HTTP_400_BAD_REQUEST)
        except zipfile.BadZipFile:
            return Response({"error": "El archivo no es un Excel válido (.xlsx)."}, status=status.HTTP_400_BAD_REQUEST)
        archivo.seek(0)

        try:
            import openpyxl
            wb = openpyxl.load_workbook(archivo, read_only=True, data_only=True)
        except Exception:
            logger.error("Error al leer archivo Excel para importación de carnets")
            return Response({"error": "No se pudo leer el archivo Excel."}, status=status.HTTP_400_BAD_REQUEST)

        # Buscar la hoja 'Detallado' o usar la primera
        ws = wb['Detallado'] if 'Detallado' in wb.sheetnames else wb.active

        # Detectar columnas por encabezado
        col_map = {}
        header_row = None
        for row_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=10, values_only=False), start=1):
            for cell in row:
                val = str(cell.value or '').strip().upper()
                if 'DNI' == val:
                    col_map['dni'] = cell.column - 1
                elif 'CARNET' in val and 'SANIDAD' in val:
                    col_map['codigo'] = cell.column - 1
                elif 'FECHA' in val and ('EXPIRA' in val or 'VENC' in val):
                    col_map['fecha_vencimiento'] = cell.column - 1
            if 'dni' in col_map and 'fecha_vencimiento' in col_map:
                header_row = row_idx
                break

        if 'dni' not in col_map or 'fecha_vencimiento' not in col_map:
            wb.close()
            return Response({
                "error": "No se encontraron las columnas requeridas (DNI y Fecha Expiración/Vencimiento) en el archivo."
            }, status=status.HTTP_400_BAD_REQUEST)

        # Obtener jurisdicción del usuario
        tiendas_permitidas = get_tiendas_jurisdiccion(request.user)
        if not tiendas_permitidas:
            wb.close()
            return Response({"error": "No tienes tiendas bajo tu jurisdicción."}, status=status.HTTP_403_FORBIDDEN)

        # Pre-cargar empleados de la jurisdicción indexados por DNI
        empleados_jurisdiccion = Empleado.objects.filter(
            idTiendaFK_id__in=tiendas_permitidas, estado=True
        ).select_related('documento_carnet')
        empleados_por_dni = {emp.dni: emp for emp in empleados_jurisdiccion if emp.dni}

        creados = []
        omitidos = []
        errores = []
        hoy = date.today()

        # Leer filas con límite para evitar carga excesiva de memoria
        rows = []
        for idx, row_data in enumerate(ws.iter_rows(min_row=header_row + 1, values_only=True)):
            if idx >= self.MAX_ROWS:
                errores.append({"fila": 0, "dni": "-", "razon": f"Archivo excede el límite de {self.MAX_ROWS} filas. Filas restantes ignoradas."})
                break
            rows.append(row_data)
        wb.close()

        with transaction.atomic():
            for i, row_data in enumerate(rows, start=header_row + 1):
                dni_raw = row_data[col_map['dni']] if col_map['dni'] < len(row_data) else None
                if not dni_raw:
                    continue

                dni = str(dni_raw).strip()
                codigo_idx = col_map.get('codigo')
                codigo_raw = row_data[codigo_idx] if codigo_idx is not None and codigo_idx < len(row_data) else None
                fecha_raw = row_data[col_map['fecha_vencimiento']] if col_map['fecha_vencimiento'] < len(row_data) else None

                # Parsear fecha de vencimiento
                fecha_vencimiento = None
                if fecha_raw:
                    if isinstance(fecha_raw, datetime):
                        fecha_vencimiento = fecha_raw.date()
                    elif isinstance(fecha_raw, date):
                        fecha_vencimiento = fecha_raw
                    else:
                        fecha_str = str(fecha_raw).strip()
                        for fmt in ('%d/%m/%Y', '%Y-%m-%d', '%d-%m-%Y'):
                            try:
                                fecha_vencimiento = datetime.strptime(fecha_str, fmt).date()
                                break
                            except ValueError:
                                continue

                if not fecha_vencimiento:
                    errores.append({"fila": i, "dni": dni, "razon": "Fecha de vencimiento inválida o vacía"})
                    continue

                # Buscar empleado
                empleado = empleados_por_dni.get(dni)
                if not empleado:
                    errores.append({"fila": i, "dni": dni, "razon": "DNI no encontrado en empleados de tu jurisdicción"})
                    continue

                # Verificar si ya tiene carnet
                carnet_existente = getattr(empleado, 'documento_carnet', None)
                codigo = str(codigo_raw).strip() if codigo_raw and str(codigo_raw).strip() not in ('NO REGISTRADO', '-', '') else None

                if carnet_existente:
                    # Omitir si los datos son idénticos (ya importado o vigente sin cambios)
                    misma_fecha = carnet_existente.fechaVencimiento == fecha_vencimiento
                    mismo_codigo = (carnet_existente.codigo or '') == (codigo or '')
                    if misma_fecha and mismo_codigo:
                        omitidos.append({
                            "dni": dni,
                            "nombre": f"{empleado.nombres} {empleado.apellidosPater}",
                            "razon": f"Ya tiene carnet con mismos datos (vence {carnet_existente.fechaVencimiento.strftime('%d/%m/%Y')})"
                        })
                        continue

                    # Omitir si tiene carnet vigente con fecha posterior a la del Excel
                    if carnet_existente.fechaVencimiento and carnet_existente.fechaVencimiento >= hoy and carnet_existente.fechaVencimiento >= fecha_vencimiento:
                        omitidos.append({
                            "dni": dni,
                            "nombre": f"{empleado.nombres} {empleado.apellidosPater}",
                            "razon": f"Ya tiene carnet vigente más reciente (vence {carnet_existente.fechaVencimiento.strftime('%d/%m/%Y')})"
                        })
                        continue

                try:
                    fields = {'fechaVencimiento': fecha_vencimiento}
                    if codigo:
                        fields['codigo'] = codigo

                    if carnet_existente:
                        Carnet.objects.filter(pk=carnet_existente.pk).update(**fields)
                    else:
                        # Importación: insertar directo sin pasar por save()/clean()
                        # para permitir datos históricos con fechas vencidas.
                        # clean() bloquea fechaVencimiento pasada, pero en migración es válido.
                        carnet = Carnet(
                            idEmpleadoFK=empleado,
                            fechaVencimiento=fecha_vencimiento,
                            fechaEmision=None,
                            codigo=codigo
                        )
                        Carnet.objects.bulk_create([carnet])

                    creados.append({
                        "dni": dni,
                        "nombre": f"{empleado.nombres} {empleado.apellidosPater}",
                        "fecha_vencimiento": fecha_vencimiento.strftime('%d/%m/%Y'),
                        "accion": "actualizado" if carnet_existente else "creado"
                    })
                except Exception as e:
                    logger.error(f"Error importando carnet para DNI {dni}: {e}")
                    errores.append({"fila": i, "dni": dni, "razon": "Error al guardar en base de datos"})

        return Response({
            "resumen": {
                "creados": len(creados),
                "omitidos": len(omitidos),
                "errores": len(errores),
                "total_procesados": len(creados) + len(omitidos) + len(errores)
            },
            "creados": creados,
            "omitidos": omitidos,
            "errores": errores
        }, status=status.HTTP_200_OK)


@login_required
def run_migrations(request):
    if not request.user.is_superuser:
       return HttpResponse("Acceso denegado. Solo superusuarios.", status=403)
    try:
        from io import StringIO
        import sys
        out = StringIO()
        call_command('migrate', stdout=out)
        return HttpResponse(f"<pre>Migraciones ejecutadas:\n{out.getvalue()}</pre>")
    except Exception as e:
        logger.error(f"Error en migración remota: {e}")
        return HttpResponse("Error al ejecutar migraciones.", status=500)


@method_decorator(login_required(login_url='signin'), name='dispatch')
class UsuarioUpdateView(UpdateView):
    model = Usuario
    form_class = UsuarioUpdateForm
    template_name = 'html/usuario_editar.html'
    success_url = reverse_lazy('home')

    def get_object(self):
        # Aseguramos que el usuario solo pueda editar SU propio perfil
        return get_object_or_404(Usuario, user=self.request.user)


    def form_valid(self, form):
        messages.success(self.request, "Tus datos han sido actualizados exitosamente.")
        return super().form_valid(form)


# --- NOTA: run_migrations está definida arriba (línea ~1342) con @login_required + is_superuser ---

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
            return Tienda.objects.select_related('idGerenteFK', 'idGerenteFK__idEmpleadoFK').prefetch_related('empleado_set').order_by('-idTiendaPK').all()
        
        # Filtro jerárquico
        from django.db.models import Q
        
        # 1. Mis propias tiendas (si soy gerente de tienda)
        q_filter = Q(idGerenteFK=usuario)

        # 2. Si es Jefe (Regional/Area), ver las de sus subordinados
        #    y huérfanas donde tenga un subordinado directo trabajando
        if "gerente de área" in rol_lower or "gerente regional" in rol_lower:
            q_filter |= Q(idGerenteFK__idJefeFK=usuario)
            q_filter |= Q(idGerenteFK__isnull=True, empleado__usuario_sistema__idJefeFK=usuario)

        return Tienda.objects.filter(q_filter, estado=True).select_related('idGerenteFK', 'idGerenteFK__idEmpleadoFK').prefetch_related('empleado_set').distinct().order_by('-idTiendaPK')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        rol_lower = self.usuario.idRolFK.nombreRol.lower() if self.usuario.idRolFK else ""
        context['can_create_store'] = "gerente de área" in rol_lower or "administrador" in rol_lower
        return context

# --- REPORTE PDF DE CARNETS ---
from datetime import timedelta
import math

def generate_pie_chart_svg(data):
    """
    Genera un string SVG de un gráfico de torta simple.
    data: dict {'label': value, ...}
    """
    total = sum(data.values())
    if total == 0:
        return ""

    colors = {
        'vigente': '#059669',      # Green
        'por_vencer': '#f59e0b',   # Amber
        'vencido': '#dc2626',      # Red
        'no_registrado': '#9ca3af' # Gray
    }

    svg_parts = [
        '<svg width="200" height="200" viewBox="-100 -100 200 200" xmlns="http://www.w3.org/2000/svg">',
        # Background circle
        '<circle cx="0" cy="0" r="100" fill="#f3f4f6" />'
    ]
    
    start_angle = 0
    for label, value in data.items():
        if value == 0: continue
        
        fraction = value / total
        angle = fraction * 360
        end_angle = start_angle + angle
        
        # Calculate coordinates
        x1 = 100 * math.cos(math.radians(start_angle - 90))
        y1 = 100 * math.sin(math.radians(start_angle - 90))
        x2 = 100 * math.cos(math.radians(end_angle - 90))
        y2 = 100 * math.sin(math.radians(end_angle - 90))
        
        large_arc_flag = 1 if angle > 180 else 0
        
        # SVG Path for wedge
        if fraction == 1:
             path = f'<circle cx="0" cy="0" r="100" fill="{colors.get(label, "#000")}" />'
        else:
             path = f'<path d="M 0 0 L {x1} {y1} A 100 100 0 {large_arc_flag} 1 {x2} {y2} Z" fill="{colors.get(label, "#000")}" stroke="white" stroke-width="2"/>'
        
        svg_parts.append(path)
        start_angle = end_angle

    svg_parts.append('</svg>')
    return "".join(svg_parts)


@login_required(login_url='signin')
def generar_reporte_carnets_pdf(request):
    import weasyprint
    from django.template.loader import render_to_string
    from django.core.files.storage import default_storage

    # 1. Recuperar tiendas bajo jurisdicción (Lógica reutilizada de panelCarnets)
    tiendas_ids_jurisdiccion = set()
    try:
        usuario = Usuario.objects.select_related('idRolFK', 'idEmpleadoFK__idTiendaFK').get(user=request.user)
        rol_lower = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else None
        
        if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK:
            tiendas_ids_jurisdiccion.add(usuario.idEmpleadoFK.idTiendaFK.idTiendaPK)

        if rol_lower in ["gerente de área", "gerente regional"]:
            subordinate_stores = Tienda.objects.filter(idGerenteFK__idJefeFK=usuario).values_list('idTiendaPK', flat=True)
            tiendas_ids_jurisdiccion.update(subordinate_stores)
        
        elif rol_lower == "administrador":
            tiendas_ids_jurisdiccion.update(Tienda.objects.values_list('idTiendaPK', flat=True))
            
    except Usuario.DoesNotExist:
         return HttpResponse("Perfil usuario no encontrado", status=400)

    # 2. Obtener datos
    tiendas = Tienda.objects.filter(pk__in=tiendas_ids_jurisdiccion).prefetch_related(
        'empleado_set', 'empleado_set__documento_carnet'
    )

    hoy = date.today()
    limite_por_vencer = hoy + timedelta(days=30)
    
    conteo = {'vigente': 0, 'por_vencer': 0, 'vencido': 0, 'no_registrado': 0}
    reporte_tiendas = []
    total_empleados = 0

    for tienda in tiendas:
        # Estadísticas Por Tienda para la tabla resumen
        store_stats = {'vigente': 0, 'por_vencer': 0, 'vencido': 0, 'no_registrado': 0}
        empleados_data = []
        for emp in tienda.empleado_set.all():
            if not emp.estado: continue # Ignorar inactivos
            
            total_empleados += 1
            status_slug = 'no_registrado'
            status_label = 'No Registrado'
            fecha_venc = None
            
            if hasattr(emp, 'documento_carnet'):
                c = emp.documento_carnet
                fecha_venc = c.fechaVencimiento
                if c.fechaVencimiento < hoy:
                    status_slug = 'vencido'
                    status_label = 'Vencido'
                elif c.fechaVencimiento <= limite_por_vencer:
                    status_slug = 'por_vencer'
                    status_label = 'Por Vencer'
                else:
                    status_slug = 'vigente'
                    status_label = 'Vigente'
            
            conteo[status_slug] += 1
            store_stats[status_slug] += 1
            
            empleados_data.append({
                'nombre_completo': f"{emp.nombres} {emp.apellidosPater}",
                'dni': emp.dni,
                'fecha_vencimiento': fecha_venc,
                'status_slug': status_slug,
                'status_label': status_label
            })
            
        # --- SORTING LOGIC ---
        # Prioridad: No Registrado (0) > Vencido (1) > Por Vencer (2) > Vigente (3)
        # Secundario: Fecha Vencimiento (Ascendente)
        priority_map = {'no_registrado': 0, 'vencido': 1, 'por_vencer': 2, 'vigente': 3}
        empleados_data.sort(key=lambda x: (
            priority_map.get(x['status_slug'], 99), 
            x['fecha_vencimiento'] or date.max,
            x['nombre_completo']
        ))

        # Preparar datos para tabla resumen (lista de diccionarios con rowspan logic en template)
        total_store = len(empleados_data)
        summary_rows = []
        if total_store > 0:
             # Orden de prioridad: OK, Por Vencer, Vencido, No Registrado
             display_order = [
                 ('vigente', 'OK', '#059669'), 
                 ('por_vencer', 'POR VENCER', '#d97706'), # Orange
                 ('vencido', 'VENCIDO', '#dc2626'), # Red
                 ('no_registrado', 'NO REGISTRADO', '#dc2626') # Red/Gray
             ]
             
             for key, label, color in display_order:
                 count = store_stats[key]
                 if count > 0:
                     pct = round((count / total_store) * 100, 2)
                     summary_rows.append({
                         'label': label,
                         'count': count,
                         'pct': pct,
                         'color': color,
                         'slug': key
                     })
        
        reporte_tiendas.append({
            'codigo': tienda.codigoTienda,
            'distrito': tienda.distrito,
            'empleados': empleados_data,
            'total_planilla': total_store,
            'summary_stats': summary_rows
        })

    # 3. Calcular porcentajes y gráfico
    porcentajes = {}
    if total_empleados > 0:
        for k, v in conteo.items():
            porcentajes[k] = round((v / total_empleados) * 100, 1)
    
    chart_svg = generate_pie_chart_svg(conteo)

    # 4. Renderizar
    html_string = render_to_string('html/reporte_carnets_pdf.html', {
        'usuario_generador': usuario.nombreUsuario,
        'fecha_generacion': datetime.now().strftime("%d/%m/%Y %H:%M"),
        'total_empleados': total_empleados,
        'conteo': conteo,
        'porcentajes': porcentajes,
        'reporte_tiendas': reporte_tiendas,
        'chart_svg': chart_svg
    })

    try:
        response = HttpResponse(content_type='application/pdf')
        response['Content-Disposition'] = 'attachment; filename="Reporte_Carnets.pdf"'
        weasyprint.HTML(string=html_string).write_pdf(response)
        return response
    except Exception as e:
        return HttpResponse(f"Error generando PDF: {e}", status=500)


# --- GESTIÓN DE EMPLEADOS ---

@method_decorator(login_required(login_url='signin'), name='dispatch')
class GestionEmpleadosView(View):
    def get(self, request, tienda_id):
        # 1. Verificar acceso a la tienda
        tienda = get_object_or_404(Tienda, pk=tienda_id)
        
        # 2. Validación de Seguridad (Jurisdicción)
        try:
            usuario = Usuario.objects.get(user=request.user)
            rol_lower = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else ""
            tiene_acceso = False

            if "administrador" in rol_lower:
                tiene_acceso = True
            elif tienda.idGerenteFK == usuario: # Gerente de Tienda (Propia)
                tiene_acceso = True
            elif tienda.idGerenteFK and tienda.idGerenteFK.idJefeFK == usuario: # Gerente de Área (Subordinada)
                tiene_acceso = True
            elif tienda.idGerenteFK is None and rol_lower in ["gerente de área", "gerente regional"]:
                # Tienda huérfana: solo si tiene un subordinado directo en esa tienda
                tiene_acceso = Usuario.objects.filter(
                    idJefeFK=usuario, idEmpleadoFK__idTiendaFK=tienda
                ).exists()
            
            if not tiene_acceso:
                # Intento final: Verificar si el usuario es "Asistente" y su tienda asignada coincide
                if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK == tienda:
                    tiene_acceso = True

            if not tiene_acceso:
                messages.error(request, "No tienes permiso para gestionar esta tienda.")
                return redirect('gestion_tiendas')

        except Usuario.DoesNotExist:
            return redirect('home')
        
        empleados = tienda.empleado_set.all().order_by('nombres')
        return render(request, 'html/gestion_empleados.html', {
            'tienda': tienda,
            'empleados': empleados
        })

@method_decorator(login_required(login_url='signin'), name='dispatch')
class EmpleadoAPIView(View):
    def post(self, request):
        import json
        try:
            data = json.loads(request.body)
            pk = data.get('idEmpleadoPK')
            tienda_id = data.get('idTiendaFK')

            # Validar jurisdicción
            tiendas = get_tiendas_jurisdiccion(request.user)

            if pk:
                empleado = get_object_or_404(Empleado, pk=pk)
                if empleado.idTiendaFK_id not in tiendas:
                    return JsonResponse({'error': 'Sin permiso sobre este empleado.'}, status=403)
            else:
                if tienda_id and int(tienda_id) not in tiendas:
                    return JsonResponse({'error': 'Sin permiso sobre esta tienda.'}, status=403)
                empleado = Empleado()
                empleado.idTiendaFK = get_object_or_404(Tienda, pk=tienda_id)
            
            # Update fields
            empleado.nombres = data.get('nombres', '').upper()
            empleado.apellidosPater = data.get('apellidosPater', '').upper()
            empleado.apellidosMater = data.get('apellidosMater', '').upper()
            empleado.dni = data.get('dni')
            empleado.cargo = data.get('cargo')
            empleado.estado = data.get('estado', True)
            
            # Save
            try:
                empleado.full_clean()
                empleado.save()

                # --- AUTO-PROMOCIÓN A USUARIO (Gerente de Tienda o Asistente Gerencial) ---
                cargo_lower = empleado.cargo.lower() if empleado.cargo else ""
                es_gerente = "gerente de tienda" in cargo_lower
                es_asistente = "asistente gerencial" in cargo_lower

                if (es_gerente or es_asistente) and empleado.estado:
                    # 1. Asegurar existencia de USER (Django Auth)
                    from django.contrib.auth.models import User
                    from appPH.models import Rol

                    user_obj = None
                    if User.objects.filter(username=empleado.dni).exists():
                        user_obj = User.objects.get(username=empleado.dni)
                    else:
                        user_obj = User.objects.create_user(username=empleado.dni, password=empleado.dni)

                    # 2. Asegurar existencia de ROL
                    rol_nombre = "Gerente de Tienda" if es_gerente else "Asistente Gerencial"
                    rol_obj, _ = Rol.objects.get_or_create(
                        nombreRol__iexact=rol_nombre, 
                        defaults={'nombreRol': rol_nombre, 'descripcion': 'Rol generado automáticamente', 'estado': True}
                    )

                    # 3. Determinar JEFE DIRECTO
                    jefe_directo = None
                    tienda_obj = empleado.idTiendaFK
                    
                    if es_gerente:
                        # Jefe -> Usuario Actual (Area Manager)
                        try:
                            jefe_directo = Usuario.objects.get(user=request.user)
                        except Usuario.DoesNotExist: pass
                    elif es_asistente:
                         # Jefe -> Gerente de Tienda (o Area Manager si no hay)
                        if tienda_obj and tienda_obj.idGerenteFK:
                            jefe_directo = tienda_obj.idGerenteFK
                        else:
                            try:
                                jefe_directo = Usuario.objects.get(user=request.user)
                            except Usuario.DoesNotExist: pass

                    # 4. Asegurar existencia de USUARIO (Perfil App) y VINCULACIÓN
                    # Buscamos por User (OneToOne)
                    try:
                        perfil = Usuario.objects.get(user=user_obj)
                        # Si existe, actualizamos
                        perfil.idRolFK = rol_obj
                        perfil.idJefeFK = jefe_directo
                        # CRÍTICO: Asegurar vínculo con empleado si estaba huérfano
                        if not perfil.idEmpleadoFK:
                            perfil.idEmpleadoFK = empleado
                        elif perfil.idEmpleadoFK != empleado:
                            # Caso raro: El usuario existe pero apuntaba a otro empleado. 
                            # Si permitimos sobrescribir:
                            perfil.idEmpleadoFK = empleado
                        perfil.save()
                    except Usuario.DoesNotExist:
                        # Fallback: Intentar buscar por nombreUsuario (DNI) si existe huérfano
                        try:
                            perfil = Usuario.objects.get(nombreUsuario=empleado.dni)
                            # Adoptar huérfano
                            perfil.user = user_obj
                            perfil.idRolFK = rol_obj
                            perfil.idJefeFK = jefe_directo
                            if not perfil.idEmpleadoFK:
                                perfil.idEmpleadoFK = empleado
                            perfil.save()
                        except Usuario.DoesNotExist:
                            # Crear nuevo perfil si no existe ni por User ni por Nombre
                            perfil = Usuario.objects.create(
                                user=user_obj,
                                idRolFK=rol_obj,
                                idJefeFK=jefe_directo,
                                idEmpleadoFK=empleado,
                                nombreUsuario=empleado.dni,
                                estado=True
                            )
                    
                    # 2. Asignar como Gerente de la Tienda (Solo si es Gerente)
                    if es_gerente:
                         tienda_obj = empleado.idTiendaFK
                         if tienda_obj and (tienda_obj.idGerenteFK is None or tienda_obj.idGerenteFK.idEmpleadoFK == empleado):
                            # Recargar usuario_sistema
                            empleado.refresh_from_db()
                            if hasattr(empleado, 'usuario_sistema'):
                                tienda_obj.idGerenteFK = empleado.usuario_sistema
                                tienda_obj.save()

                return JsonResponse({'success': True, 'id': empleado.idEmpleadoPK})

                return JsonResponse({'success': True, 'id': empleado.idEmpleadoPK})
            except ValidationError as e:
                 logger.warning(f"Error validación promoción gerente: {e}")
                 return JsonResponse({'error': 'Error de validación al promocionar gerente.'}, status=400)
            except Exception as e:
                 logger.error(f"Error al promocionar gerente: {e}")
                 return JsonResponse({'error': 'Error interno del servidor.'}, status=500)

        except Exception as e:
            logger.error(f"Error en gestión de empleados: {e}")
            return JsonResponse({'error': 'Error interno del servidor.'}, status=500)


class EmpleadoImportExcelAPIView(APIView):
    """
    POST /api/empleados/import-excel/
    Importa empleados desde un archivo Excel (.xlsx) para una tienda específica.
    Filtra filas por codigoTienda, consulta RENIEC por DNI, crea empleados nuevos.
    """
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = (MultiPartParser, FormParser)

    MAX_FILE_SIZE = 5 * 1024 * 1024
    MAX_ROWS = 1000

    CARGO_MAP = {
        'asistente de tienda': 'Asistente gerencial',
        'asistente': 'Asistente gerencial',
        'entrenador ph': 'Entrenador',
        'entrenador': 'Entrenador',
        'gerente de tienda': 'Gerente de tienda',
    }

    def _map_cargo(self, cargo_irest, cargo_micros):
        """Mapea cargo del Excel al cargo del sistema."""
        for raw in [cargo_irest, cargo_micros]:
            if not raw:
                continue
            raw_lower = raw.strip().lower()
            # Buscar coincidencia exacta primero
            if raw_lower in self.CARGO_MAP:
                return self.CARGO_MAP[raw_lower]
            # Buscar coincidencia parcial
            for key, val in self.CARGO_MAP.items():
                if key in raw_lower:
                    return val
            # Heurísticas por palabras clave
            if 'part time' in raw_lower or 'part-time' in raw_lower:
                return 'Part-time'
            if 'full time' in raw_lower or 'full-time' in raw_lower:
                return 'Full-time'
        return 'Part-time'  # Default seguro

    def _consultar_reniec(self, dni):
        """Consulta la API de RENIEC para obtener nombres por DNI."""
        import json as json_mod
        import urllib.request
        from decouple import config as env_config

        token = env_config('APIPERU_TOKEN', default='')
        if not token:
            return None

        try:
            url = "https://apiperu.dev/api/dni"
            payload = json_mod.dumps({'dni': dni}).encode('utf-8')
            req = urllib.request.Request(url, data=payload, headers={
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {token}'
            })
            with urllib.request.urlopen(req, timeout=10) as response:
                res_data = json_mod.loads(response.read().decode('utf-8'))
                if res_data.get('success') and res_data.get('data'):
                    data = res_data['data']
                    return {
                        'nombres': data.get('nombres', ''),
                        'apellido_paterno': data.get('apellido_paterno', ''),
                        'apellido_materno': data.get('apellido_materno', ''),
                    }
        except Exception as e:
            logger.warning(f"RENIEC lookup falló para DNI {dni}: {e}")
        return None

    def _parsear_nombre_excel(self, nombre_completo):
        """Parsea 'NOMBRES APELLIDO1 APELLIDO2' del Excel como fallback."""
        partes = nombre_completo.strip().split() if nombre_completo else []
        if len(partes) >= 3:
            # Heurística: últimas 2 palabras son apellidos
            return {
                'nombres': ' '.join(partes[:-2]),
                'apellido_paterno': partes[-2],
                'apellido_materno': partes[-1],
            }
        elif len(partes) == 2:
            return {'nombres': partes[0], 'apellido_paterno': partes[1], 'apellido_materno': ''}
        elif len(partes) == 1:
            return {'nombres': partes[0], 'apellido_paterno': '', 'apellido_materno': ''}
        return None

    def post(self, request):
        # Validar rol
        try:
            usuario = Usuario.objects.select_related('idRolFK').get(user=request.user)
            rol = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else ""
        except Usuario.DoesNotExist:
            return Response({"error": "Perfil no encontrado."}, status=status.HTTP_403_FORBIDDEN)

        from appPH.constantes import ROLES_GERENCIALES
        if rol not in ROLES_GERENCIALES:
            return Response({"error": "No tienes permisos para importar empleados."}, status=status.HTTP_403_FORBIDDEN)

        # Obtener tienda destino
        tienda_id = request.data.get('tienda_id')
        if not tienda_id:
            return Response({"error": "No se especificó la tienda."}, status=status.HTTP_400_BAD_REQUEST)

        tiendas_permitidas = get_tiendas_jurisdiccion(request.user)
        try:
            tienda_id = int(tienda_id)
        except (ValueError, TypeError):
            return Response({"error": "ID de tienda inválido."}, status=status.HTTP_400_BAD_REQUEST)

        if tienda_id not in tiendas_permitidas:
            return Response({"error": "Sin permiso sobre esta tienda."}, status=status.HTTP_403_FORBIDDEN)

        tienda = get_object_or_404(Tienda, pk=tienda_id)

        # Validar archivo
        archivo = request.FILES.get('archivo')
        if not archivo:
            return Response({"error": "No se envió ningún archivo."}, status=status.HTTP_400_BAD_REQUEST)

        if archivo.size > self.MAX_FILE_SIZE:
            return Response({"error": "El archivo excede el límite de 5 MB."}, status=status.HTTP_400_BAD_REQUEST)

        header = archivo.read(4)
        archivo.seek(0)
        if header[:4] != b'PK\x03\x04':
            return Response({"error": "El archivo no es un Excel válido (.xlsx)."}, status=status.HTTP_400_BAD_REQUEST)

        import zipfile
        try:
            with zipfile.ZipFile(archivo) as zf:
                total_uncompressed = sum(zi.file_size for zi in zf.infolist())
                if total_uncompressed > 50 * 1024 * 1024:
                    return Response({"error": "El archivo excede el tamaño descomprimido permitido."}, status=status.HTTP_400_BAD_REQUEST)
        except zipfile.BadZipFile:
            return Response({"error": "El archivo no es un Excel válido (.xlsx)."}, status=status.HTTP_400_BAD_REQUEST)
        archivo.seek(0)

        try:
            import openpyxl
            wb = openpyxl.load_workbook(archivo, read_only=True, data_only=True)
        except Exception:
            return Response({"error": "No se pudo leer el archivo Excel."}, status=status.HTTP_400_BAD_REQUEST)

        ws = wb['Detallado'] if 'Detallado' in wb.sheetnames else wb.active

        # Detectar columnas
        col_map = {}
        header_row = None
        for row_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=10, values_only=False), start=1):
            for cell in row:
                val = str(cell.value or '').strip().upper()
                if val == 'DNI':
                    col_map['dni'] = cell.column - 1
                elif val == 'TIENDA' or (val == 'TIENDA' in val):
                    col_map['tienda'] = cell.column - 1
                elif 'COLABORADOR' in val or val == 'NOMBRE':
                    col_map['nombre'] = cell.column - 1
                elif 'CARGO MICROS' in val:
                    col_map['cargo_micros'] = cell.column - 1
                elif 'CARGO IREST' in val or 'CARGO' in val:
                    col_map['cargo_irest'] = cell.column - 1
            if 'dni' in col_map:
                header_row = row_idx
                break

        if 'dni' not in col_map:
            wb.close()
            return Response({"error": "No se encontró la columna DNI en el archivo."}, status=status.HTTP_400_BAD_REQUEST)

        # Leer filas con límite
        rows = []
        for idx, row_data in enumerate(ws.iter_rows(min_row=header_row + 1, values_only=True)):
            if idx >= self.MAX_ROWS:
                break
            rows.append(row_data)
        wb.close()

        # DNIs existentes en la tienda
        dnis_existentes = set(
            Empleado.objects.filter(idTiendaFK=tienda).values_list('dni', flat=True)
        )

        # Filtrar filas de la tienda actual
        # Extraer parte numérica de codigoTienda: "PH 030" → "30"
        import re
        match_tienda = re.search(r'(\d+)', str(tienda.codigoTienda))
        codigo_tienda_num = match_tienda.group(1).lstrip('0') if match_tienda else str(tienda.codigoTienda)

        creados = []
        omitidos = []
        errores = []

        with transaction.atomic():
            for i, row_data in enumerate(rows, start=header_row + 1):
                # Filtrar por tienda si existe la columna
                if 'tienda' in col_map and col_map['tienda'] < len(row_data):
                    tienda_cell = str(row_data[col_map['tienda']] or '')
                    # Extraer parte numérica: "PH 030 - CHICLAYO" → "30"
                    match_excel = re.search(r'(\d+)', tienda_cell)
                    codigo_excel_num = match_excel.group(1).lstrip('0') if match_excel else ''
                    if codigo_excel_num != codigo_tienda_num:
                        continue  # Fila de otra tienda, saltar silenciosamente

                # Obtener DNI
                dni_raw = row_data[col_map['dni']] if col_map['dni'] < len(row_data) else None
                if not dni_raw:
                    continue
                dni = str(dni_raw).strip()
                if not re.match(r'^\d{8}$', dni):
                    errores.append({"fila": i, "dni": dni, "razon": "DNI inválido (debe ser 8 dígitos)"})
                    continue

                # Ya existe?
                if dni in dnis_existentes:
                    nombre_col = col_map.get('nombre')
                    nombre_excel = str(row_data[nombre_col]).strip() if nombre_col is not None and nombre_col < len(row_data) and row_data[nombre_col] else dni
                    omitidos.append({"dni": dni, "nombre": nombre_excel, "razon": "Ya existe en esta tienda"})
                    continue

                # Consultar RENIEC
                reniec = self._consultar_reniec(dni)

                # Fallback: nombre del Excel
                nombre_col = col_map.get('nombre')
                nombre_excel = str(row_data[nombre_col]).strip() if nombre_col is not None and nombre_col < len(row_data) and row_data[nombre_col] else None

                if reniec:
                    nombres = reniec['nombres'].upper()
                    ap_paterno = reniec['apellido_paterno'].upper()
                    ap_materno = reniec['apellido_materno'].upper()
                    fuente = 'RENIEC'
                elif nombre_excel:
                    parsed = self._parsear_nombre_excel(nombre_excel)
                    if parsed:
                        nombres = parsed['nombres'].upper()
                        ap_paterno = parsed['apellido_paterno'].upper()
                        ap_materno = parsed['apellido_materno'].upper()
                        fuente = 'Excel'
                    else:
                        errores.append({"fila": i, "dni": dni, "razon": "No se pudo obtener nombre (RENIEC falló y Excel vacío)"})
                        continue
                else:
                    errores.append({"fila": i, "dni": dni, "razon": "No se pudo obtener nombre (RENIEC falló y Excel vacío)"})
                    continue

                # Mapear cargo
                cargo_irest_col = col_map.get('cargo_irest')
                cargo_micros_col = col_map.get('cargo_micros')
                cargo_irest = str(row_data[cargo_irest_col]).strip() if cargo_irest_col is not None and cargo_irest_col < len(row_data) and row_data[cargo_irest_col] else None
                cargo_micros = str(row_data[cargo_micros_col]).strip() if cargo_micros_col is not None and cargo_micros_col < len(row_data) and row_data[cargo_micros_col] else None
                cargo = self._map_cargo(cargo_irest, cargo_micros)

                try:
                    emp = Empleado(
                        idTiendaFK=tienda,
                        nombres=nombres,
                        apellidosPater=ap_paterno,
                        apellidosMater=ap_materno,
                        dni=dni,
                        cargo=cargo,
                        estado=True
                    )
                    Empleado.objects.bulk_create([emp])
                    dnis_existentes.add(dni)

                    creados.append({
                        "dni": dni,
                        "nombre": f"{nombres} {ap_paterno} {ap_materno}",
                        "cargo": cargo,
                        "fuente": fuente
                    })
                except Exception as e:
                    logger.error(f"Error creando empleado DNI {dni}: {e}")
                    errores.append({"fila": i, "dni": dni, "razon": "Error al guardar en base de datos"})

        return Response({
            "resumen": {
                "creados": len(creados),
                "omitidos": len(omitidos),
                "errores": len(errores),
                "total_procesados": len(creados) + len(omitidos) + len(errores)
            },
            "creados": creados,
            "omitidos": omitidos,
            "errores": errores
        }, status=status.HTTP_200_OK)


@method_decorator(login_required(login_url='signin'), name='dispatch')
class TiendaCreateAPIView(View):
    def post(self, request):
        import json
        try:
            data = json.loads(request.body)
            usuario = Usuario.objects.get(user=request.user)
            rol_lower = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else ""

            # 1. Validar Permisos
            if rol_lower not in ["gerente de área", "gerente regional", "administrador"]:
                return JsonResponse({'error': 'No tienes permisos para crear tiendas.'}, status=403)

            # 2. Determinar Marca (Inferencia)
            marca = None
            # Intento A: Desde su asignación directa (si fuera gerente de tienda, pero aquí es de área)
            if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK:
                marca = usuario.idEmpleadoFK.idTiendaFK.idMarcaFK
            
            # Intento B: Desde sus subordinados (Tiendas que ya gestiona)
            if not marca:
                tienda_existente = Tienda.objects.filter(idGerenteFK__idJefeFK=usuario).first()
                if tienda_existente:
                    marca = tienda_existente.idMarcaFK
            
            # Intento C: Fallback para Admin o si es la primera tienda absoluta
            if not marca:
                # Si es admin, quizás permitir elegir, pero por ahora tomamos la primera marca activa
                # O lanzamos error si no se puede determinar
                 marca = Marca.objects.filter(estado=True).first()

            if not marca:
                 return JsonResponse({'error': 'No se pudo determinar la marca de la tienda. Contacte soporte.'}, status=400)

            # 3. Transacción Atómica
            from django.db import transaction
            from django.contrib.auth.models import User
            
            with transaction.atomic():
                # --- Validar Código Tienda ---
                codigo = data.get('codigoTienda', '').strip().upper()
                if Tienda.objects.filter(codigoTienda=codigo).exists():
                    return JsonResponse({'error': f'El código {codigo} ya existe.'}, status=400)

                # --- Crear Tienda (Inicial) ---
                tienda = Tienda.objects.create(
                    idMarcaFK=marca,
                    codigoTienda=codigo,
                    departamento=data.get('departamento'),
                    provincia=data.get('provincia'),
                    distrito=data.get('distrito'),
                    direccion=data.get('direccion'),
                    estado=True
                )

                # --- Lógica de Gerente ---
                if data.get('asignarGerente'):
                    g_dni = data.get('g_dni', '').strip()
                    g_email = data.get('g_email', '').strip() or None
                    
                    # Validaciones básicas
                    if not g_dni or len(g_dni) != 8:
                        raise Exception("El DNI del gerente debe tener 8 dígitos.")
                    
                    # 1. EMPLEADO: Buscar o Crear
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
                        # Si ya existe, actualizamos su tienda actual a la nueva
                        empleado.idTiendaFK = tienda
                        # No sobrescribimos nombres por respeto a datos previos, salvo que estén vacíos? Mejor dejar intacto.
                        if "gerente" not in (empleado.cargo or "").lower():
                            empleado.cargo = "Gerente de Tienda"
                        empleado.save()

                    # 2. USER: Buscar o Crear
                    user_obj = None
                    if User.objects.filter(username=g_dni).exists():
                         user_obj = User.objects.get(username=g_dni)
                    else:
                         user_obj = User.objects.create_user(username=g_dni, email=g_email, password=g_dni)

                    # 3. ROL
                    try:
                        rol_gerente = Rol.objects.get(nombreRol__iexact="Gerente de Tienda")
                    except Rol.DoesNotExist:
                        rol_gerente = Rol.objects.create(nombreRol="Gerente de Tienda", descripcion="Responsable de tienda", estado=True)

                    # 4. USUARIO (Perfil): Buscar o Crear
                    try:
                        nuevo_perfil = Usuario.objects.get(user=user_obj)
                        # Actualizar Jerarquía y Rol
                        nuevo_perfil.idRolFK = rol_gerente
                        nuevo_perfil.idJefeFK = usuario
                        nuevo_perfil.idEmpleadoFK = empleado
                        nuevo_perfil.save()
                    except Usuario.DoesNotExist:
                        nuevo_perfil = Usuario.objects.create(
                            user=user_obj,
                            idRolFK=rol_gerente,
                            idJefeFK=usuario, # El creador (Gerente de Área) es el jefe
                            idEmpleadoFK=empleado,
                            nombreUsuario=g_dni,
                            email=g_email,
                            estado=True
                        )
                    
                    # 5. Asignar Gerente a Tienda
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
            rol_lower = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else ""
            
            # Validar Permisos (Admin o Jefe Directo)
            es_admin = "administrador" in rol_lower
            es_jefe_directo = False
            
            if tienda.idGerenteFK and tienda.idGerenteFK.idJefeFK == usuario:
                es_jefe_directo = True
            elif tienda.idGerenteFK is None and ("gerente de área" in rol_lower or "gerente regional" in rol_lower):
                 # Tienda huérfana: solo si tiene un subordinado directo en esa tienda
                 es_jefe_directo = Usuario.objects.filter(
                     idJefeFK=usuario, idEmpleadoFK__idTiendaFK=tienda
                 ).exists()

            if not (es_admin or es_jefe_directo):
                 return JsonResponse({'error': 'No tienes permiso para dar de baja esta tienda.'}, status=403)
            
            from django.db import transaction
            with transaction.atomic():
                # 1. Desactivar Tienda
                tienda.estado = False
                tienda.idGerenteFK = None # Desvincular del Area Manager
                tienda.save()
                
                # 2. Desactivar Empleados
                tienda.empleado_set.update(estado=False)
                
                # 3. Desactivar Usuarios de esos empleados
                Usuario.objects.filter(idEmpleadoFK__idTiendaFK=tienda).update(estado=False)
                
            logger.warning(f"🗑️ TIENDA DADA DE BAJA: Tienda=[{tienda.codigoTienda}] ID=[{tienda.pk}] por Usuario=[{request.user.username}]")
            return JsonResponse({'success': True, 'message': 'Tienda dada de baja correctamente.'})
            
        except Exception as e:
            logger.error(f"Error dando de baja tienda {pk}: {e}")
            return JsonResponse({'error': 'Error interno del servidor.'}, status=500)

@method_decorator(login_required(login_url='signin'), name='dispatch')
class ConsultaDNIView(View):
    def post(self, request):
        import json
        import urllib.request
        
        try:
            data = json.loads(request.body)
            dni = data.get('dni')
            if not dni or len(dni) != 8:
                return JsonResponse({'success': False, 'message': 'DNI inválido'})
            
            # API Peru dev - token desde variable de entorno
            from decouple import config as env_config
            token = env_config('APIPERU_TOKEN', default='')
            if not token:
                return JsonResponse({'success': False, 'message': 'Token de API no configurado'}, status=500)
            url = "https://apiperu.dev/api/dni"
            payload = json.dumps({'dni': dni}).encode('utf-8')
            
            req = urllib.request.Request(url, data=payload, headers={
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {token}'
            })
            
            with urllib.request.urlopen(req) as response:
                res_data = json.loads(response.read().decode('utf-8'))
                # Map API response 'data' to flat structure if needed, or pass transparently
                # API returns: {"success": true, "data": {...}}
                return JsonResponse(res_data)
                
        except Exception as e:
            logger.error(f"Error consultando DNI: {e}")
            return JsonResponse({'success': False, 'message': 'Error al consultar el DNI.'}, status=500)
