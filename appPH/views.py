import os
from django.forms import ValidationError
from django.shortcuts import redirect, render, get_object_or_404
from django.template.loader import render_to_string
from django.contrib.auth import logout, authenticate, login
from django.contrib.auth.decorators import login_required
from django.utils.decorators import method_decorator
from django.db import transaction
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib import messages
from django.utils import timezone
from django.db.models import Q, Prefetch
from django.conf import settings
from .models import Usuario, Auditoria, DetalleAuditoria, Evidencia, TipoAuditoria, Tienda, Carnet, Empleado
from .forms import RegistroUsuarioForm
from datetime import datetime, date, timedelta
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions, generics
from rest_framework.parsers import MultiPartParser, FormParser
from weasyprint import HTML, CSS
from django.http import HttpResponse
from .serializers import ( EvidenciaSerializer, DetalleAuditoriaSerializer, 
                          AuditoriaCreacionSerializer, UsuarioEstadoSerializer, CarnetSerializer)
from .utils import get_tienda_path_components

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
        "administrador", "admin"
    ]
    es_rol_gestion_visible = rol_lower in ROLES_GESTION_VISIBLE

    # --- 2. SISTEMA DE NOTIFICACIONES (CARNETS) ---
    notificaciones = []
    tiendas_ids_jurisdiccion = []

    # 2.1. Determinar Jurisdicción
    if rol_lower in ["gerente de tienda", "asistente gerencial"]:
        if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK:
            tiendas_ids_jurisdiccion.append(usuario.idEmpleadoFK.idTiendaFK.idTiendaPK)
            
    elif rol_lower in ["gerente de área", "gerente regional"]:
        tiendas_ids_jurisdiccion = list(Tienda.objects.filter(
            idGerenteFK__idJefeFK=usuario
        ).values_list('idTiendaPK', flat=True))
        
    elif es_administrador:
        tiendas_ids_jurisdiccion = list(Tienda.objects.values_list('idTiendaPK', flat=True))

    # 2.2. Buscar Carnets por Vencer
    if tiendas_ids_jurisdiccion:
        hoy = date.today()
        fecha_limite = hoy + timedelta(days=30)
        
        carnets_proximos = Carnet.objects.filter(
            idEmpleadoFK__idTiendaFK__in=tiendas_ids_jurisdiccion,
            fechaVencimiento__range=[hoy, fecha_limite]
        ).select_related('idEmpleadoFK', 'idEmpleadoFK__idTiendaFK').order_by('fechaVencimiento')

        # 2.3. Formatear
        for carnet in carnets_proximos:
            dias_restantes = (carnet.fechaVencimiento - hoy).days
            tipo_alerta = 'urgente' if dias_restantes <= 7 else 'aviso'
            
            notificaciones.append({
                'titulo': 'Vencimiento Próximo',
                'mensaje': f"El carnet de <strong>{carnet.idEmpleadoFK.nombres}</strong> ({carnet.idEmpleadoFK.idTiendaFK.codigoTienda}) vence en {dias_restantes} días.",
                'fecha': carnet.fechaVencimiento,
                'tipo': tipo_alerta,
                'url': 'panel_carnets'
            })

    # --- DEBUG ---
    print(f"--- DEBUG GESTIÓN TIENDAS ---")
    print(f"Rol detectado: '{rol_lower}'")
    print(f"¿Está en la lista visible?: {es_rol_gestion_visible}")
    # 🛑 CORRECCIÓN: Usamos la variable correcta 'puede_gestionar_tiendas'
    print(f"¿Tiene permisos funcionales?: {puede_gestionar_tiendas}") 

    return render(request, 'html/index.html', {
        'usuario': usuario,
        'rol': rol_lower,
        
        'puede_aprobar_usuarios': puede_aprobar_usuarios,
        'puede_gestionar_tiendas': puede_gestionar_tiendas,
        'es_rol_gestion_visible': es_rol_gestion_visible, # Necesario para el if/else del template
        
        'notificaciones': notificaciones,
    })
    
# appPH/views.py

def SignIn(request):
    # Evita recargar login si ya hay sesión
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            username = form.cleaned_data.get('username')
            password = form.cleaned_data.get('password')
            
            # 1. Verificar credenciales (Usuario/Pass correctos)
            user = authenticate(username=username, password=password)
            
            if user is not None:
                # 🛑 2. VALIDACIÓN DE ESTADO (NUEVA LÓGICA) 🛑
                try:
                    perfil = user.cuenta_usuario
                    
                    # Si el estado es False, BLOQUEAR EL ACCESO
                    if not perfil.estado:
                        # Opción A: Mostrar error y no loguear
                        form.add_error(None, "Tu cuenta está inactiva o pendiente de aprobación.")
                        return render(request, 'html/signin.html', {'form': form})
                        
                        # Opción B: Si quieres mandarlos al Lobby para que vean el estado
                        # login(request, user)
                        # return redirect('lobby')

                except AttributeError:
                    # El usuario existe en Django pero no tiene perfil 'Usuario'
                    # Esto suele pasar con superusuarios creados por consola.
                    # Decidir si permitir o bloquear. Por seguridad, bloqueamos si no es superuser.
                    if not user.is_superuser:
                        form.add_error(None, "Error de perfil. Contacte al administrador.")
                        return render(request, 'html/signin.html', {'form': form})

                # 3. Si pasó la validación, INICIAR SESIÓN
                login(request, user)
                
                # Redirección basada en Rol (Pendiente -> Lobby)
                # Aunque si está inactivo ya lo bloqueamos arriba, esto maneja casos de "Rol Pendiente" pero "Estado Activo"
                try:
                    if user.cuenta_usuario.idRolFK.nombreRol.lower() == "pendiente":
                        return redirect('lobby')
                except:
                    pass

                return redirect('home')
            else:
                # Credenciales inválidas
                form.add_error(None, "Usuario o contraseña incorrectos.")
    else:
        form = AuthenticationForm()

    return render(request, 'html/signin.html', {'form': form})

def signup(request):

    if request.method == 'POST':

        form = RegistroUsuarioForm(request.POST)

        if form.is_valid():

            form.save()

            return redirect('signin')

    else:

        form = RegistroUsuarioForm()

    return render(request, 'html/signup.html', {'form': form})

def logout_view(request):

    logout(request)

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
        # CORRECCIÓN: Usamos la consulta optimizada
        usuario = Usuario.objects.select_related('idRolFK').get(user=request.user)
    except Usuario.DoesNotExist:
        logout(request)
        return redirect('signin')

    if not usuario.estado or not usuario.idRolFK:
        logout(request)
        return redirect('signin')
    # Pasamos el tipo de auditoria activos
    tipos_auditoria = TipoAuditoria.objects.all().order_by('nombreTipo')

    return render(request, 'html/panel-auditorias.html', {'usuario': usuario, 'tipos_auditoria': tipos_auditoria,})

@login_required(login_url='signin')
def auditoriaResponder(request, pk):
    try:
        # 1. Obtener la Auditoria
        auditoria = Auditoria.objects.get(idAuditoriaPK=pk, estado=True)
        
        # 2. Obtener todos los DetalleAuditoria asociados.
        #    Ordenamos por el orden de la Categoría y luego por el orden de la Pregunta
        detalles_de_esta_auditoria = DetalleAuditoria.objects.filter(
            idAuditoriaFK=auditoria
        ).select_related(
            'idPreguntaFK',                    # Acceso directo a Pregunta
            'idPreguntaFK__idCategoriaFK'      # Acceso directo a Categoría (para evitar consultas N+1)
        ).order_by(
            'idPreguntaFK__idCategoriaFK__orden', # Ordenar por el orden de la Categoría
            'idPreguntaFK__orden'                 # Ordenar por el orden de la Pregunta dentro
        )
        
        # 3. AGRUPAMIENTO EN PYTHON
        categorias_agrupadas_dict = {}
        
        for detalle in detalles_de_esta_auditoria:
            categoria_obj = detalle.idPreguntaFK.idCategoriaFK
            categoria_key = categoria_obj.idCategoriaPK # Usamos el PK como clave

            if categoria_key not in categorias_agrupadas_dict:
                # Inicializar el grupo si no existe
                categorias_agrupadas_dict[categoria_key] = {
                    'nombre': categoria_obj.nombreCategoria,
                    'orden': categoria_obj.orden,
                    'detalles': [] # Lista para almacenar los objetos DetalleAuditoria
                }
                
            # Agregar el DetalleAuditoria a su grupo
            categorias_agrupadas_dict[categoria_key]['detalles'].append(detalle)

        # 4. Convertir el diccionario a una lista y asegurarse de que el orden de la Categoría se respete
        categorias_lista = sorted(
            list(categorias_agrupadas_dict.values()), 
            key=lambda x: x['orden']
        )
        
    except Auditoria.DoesNotExist:
        messages.error(request, "La auditoría no existe o ya ha sido finalizada.")
        return redirect('panelauditorias') 

    return render(request, 'html/auditoria.html', {
        'auditoria': auditoria,
        'categorias_agrupadas': categorias_lista, # <-- Usamos la lista agrupada
    })

@method_decorator(login_required, name='dispatch')
class AuditoriaAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated] 

    def get(self, request, *args, **kwargs):
        try:
            # CORRECCIÓN: Usar 'cuenta_usuario'
            usuario = request.user.cuenta_usuario 
            tienda = usuario.idEmpleadoFK.idTiendaFK 
        except AttributeError:
            return Response({"error": "Perfil de usuario o tienda no asignados."}, status=status.HTTP_400_BAD_REQUEST)

        # Buscar auditoría activa (estado=True)
        auditoria_activa = Auditoria.objects.filter(
            idTiendaFK=tienda, 
            estado=True
        ).first()

        if auditoria_activa:
            serializer = AuditoriaCreacionSerializer(auditoria_activa)
            return Response(serializer.data, status=status.HTTP_200_OK)
        else:
            return Response({"mensaje": "No hay auditoría activa."}, status=status.HTTP_404_NOT_FOUND)


    def post(self, request, *args, **kwargs):
        serializer = AuditoriaCreacionSerializer(data=request.data)
        
        if serializer.is_valid():
            try:
                usuario = request.user.cuenta_usuario
                tienda_asignada = usuario.idEmpleadoFK.idTiendaFK
            except AttributeError:
                return Response({"error": "Perfil de usuario, Empleado o Tienda no asignados."}, status=status.HTTP_400_BAD_REQUEST)
            
            auditoria = serializer.save(
            idGerenteFK=usuario, 
            idTiendaFK=tienda_asignada
            )
            return Response({
                "id": auditoria.idAuditoriaPK, 
                "mensaje": "Auditoría iniciada correctamente."
            }, status=status.HTTP_201_CREATED)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

@method_decorator(login_required, name='dispatch')
class AuditoriaFinalizarAPIView(APIView):
    
    def post(self, request, pk):
        try:
            # Solo permitir finalizar auditorías propias y activas
            auditoria = get_object_or_404(
                Auditoria.objects.all(), # Usar objects.all() para get_object_or_404
                pk=pk, 
                idGerenteFK=request.user.cuenta_usuario, 
                estado=True
            )
        except Exception: # Capturar error de 404/No Existe
            return Response({"error": "Auditoría no encontrada o no activa."}, 
                            status=status.HTTP_404_NOT_FOUND)

        # 🛑 INICIO DEL BLOQUE DE VALIDACIÓN DE INTEGRIDAD 🛑
        try:
            # 1. Verificar la integridad de CADA DetalleAuditoria antes de cerrar
            detalles = auditoria.items_auditoria.all()
            
            with transaction.atomic():
                for detalle in detalles:
                    # Ejecutar la validación del modelo (DetalleAuditoria.clean())
                    # Esto verificará si se marcó NO CUMPLE sin observación, etc.
                    detalle.full_clean()
                
                # Si todos los detalles son válidos, procedemos al cierre:
                
                # 2. Cambiar el estado a False (Dispara el cálculo del resultado en save())
                auditoria.estado = False
                
                # 3. Guardar (Dispara Auditoria.save() y guarda el resultado)
                auditoria.save()
            
            # 4. Retornar el resultado final
            return Response({
                "id": auditoria.idAuditoriaPK, 
                "resultado_final": auditoria.resultado,
                "mensaje": "Auditoría finalizada y resultado calculado."
            }, status=status.HTTP_200_OK)

        except ValidationError as e:
            #CAPTURAR EL ERROR DE VALIDACIÓN DE DETALLE
            # Si un detalle falla, se lanza el error ANTES de que auditoria.save() se ejecute.
            return Response(e.message_dict, status=status.HTTP_400_BAD_REQUEST)
        
        except Exception as e:
            # Fallo del servidor (500)
            return Response({"error": f"Error inesperado durante el cierre: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class EvidenciaCreateAPIView(generics.CreateAPIView):
    """
    Crea un nuevo registro de Evidencia, manejando la subida del archivo.
    URL: POST /api/evidencias/
    """
    queryset = Evidencia.objects.all()
    serializer_class = EvidenciaSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    # Especificar los parsers para manejar archivos subidos
    parser_classes = (MultiPartParser, FormParser) 
    
    def perform_create(self, serializer):
        """ Lógica que se ejecuta antes de guardar el objeto. """
        # Ejecuta el guardado. La validación se hace en el serializador.
        serializer.save()

class DetalleAuditoriaAPIView(generics.RetrieveUpdateAPIView):
    """
    Permite obtener y actualizar el detalle (verificacion, detalle) de una pregunta específica.
    Generalmente se accede por: PUT /api/detalles/<pk>/
    """
    queryset = DetalleAuditoria.objects.all()
    serializer_class = DetalleAuditoriaSerializer
    permission_classes = [permissions.IsAuthenticated]

    # No se permite la creación desde esta vista (usaríamos generics.ListCreateAPIView si fuera el caso)
    # Asumimos que los DetalleAuditoria se crean automáticamente al iniciar la Auditoria.
    
    # Nota: Si usas PUT, se requiere enviar TODOS los campos. PATCH es más flexible.
    # generics.RetrieveUpdateAPIView soporta ambos.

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
            print(f"[DEBUG] Acceso Gte. Tienda. Viendo tienda: {tienda_propia_id}")
        else:
            messages.warning(request, "No tienes una tienda asignada en tu perfil de empleado.")
            
    elif rol_nombre in ["gerente de área", "gerente regional"]:
        # Lógica para Gerente de Área/Regional: Tiendas de sus subordinados
        # (Donde el Gerente de Tienda tiene a 'usuario' como 'idJefeFK')
        tiendas_subordinadas = Tienda.objects.filter(
            idGerenteFK__idJefeFK=usuario
        ).values_list('idTiendaPK', flat=True)
        
        tiendas_permitidas_ids.update(tiendas_subordinadas)
        print(f"[DEBUG] Acceso Gte. Área. Viendo tiendas: {list(tiendas_permitidas_ids)}")

    elif rol_nombre == "administrador":
        # Lógica para Admin: Ver todo
        tiendas_permitidas_ids.update(
            Tienda.objects.values_list('idTiendaPK', flat=True)
        )
        print("[DEBUG] Acceso Administrador. Viendo todas las tiendas.")
        
    # Si el usuario tiene otro rol (ej. "Pendiente"), la lista quedará vacía y no verá nada.

    
    # --- PASO 3: FILTRAR AUDITORÍAS BASADO EN LA JURISDICCIÓN ---
    
    # Solo mostramos auditorías cerradas (estado=False) Y que tengan resultado
    auditorias_historial = Auditoria.objects.filter(
        idTiendaFK__in=list(tiendas_permitidas_ids), #  Filtro de seguridad
        estado=False, 
        resultado__isnull=False 
    ).select_related(
        'idTiendaFK', 'idTipoFK', 'idGerenteFK' # Optimizamos la carga
    ).order_by('-fechaHora')

    return render(request, 'html/historial-auditorias.html', {
        'auditorias': auditorias_historial,
        'tiendas_ids': list(tiendas_permitidas_ids), # Pasamos la lista de IDs al template
    })

@login_required
def generar_reporte_pdf(request, pk):
    try:
        
        # Cargamos la auditoría y TODA la jerarquía necesaria en una sola consulta
        auditoria = get_object_or_404(
            Auditoria.objects.select_related(
                'idTiendaFK', 
                'idTiendaFK__idGerenteFK',                 # Gerente de Tienda (el auditado)
                'idTiendaFK__idGerenteFK__idJefeFK',        # Gerente de Área (Jefe del Gte. Tienda)
                'idTiendaFK__idGerenteFK__idJefeFK__idEmpleadoFK',
                'idGerenteFK',                             # Usuario Creador (el auditor)
                'idGerenteFK__idEmpleadoFK'              # Empleado Creador (el auditor)
            ), 
            pk=pk, 
            estado=False, 
            resultado__isnull=False
        )

        if settings.MEDIA_ROOT.startswith('/'):
            # Linux/Mac
            media_root_uri = f"file://{settings.MEDIA_ROOT}"
        else:
            # Windows: Necesita un slash extra y barras invertidas corregidas
            media_root_uri = f"file:///{settings.MEDIA_ROOT.replace(os.sep, '/')}"

        context = {
            # ... (tus otras variables) ...
            'media_root': media_root_uri, # <--- AGREGAR ESTA VARIABLE
        }

        # 1.1. LÓGICA DE ROLES
        
        # Rol 1: Encargado de turno (El Auditor/Creador)
        creador_auditoria_usuario = auditoria.idGerenteFK
        empleado_creador = creador_auditoria_usuario.idEmpleadoFK # Acceso directo (precargado)
        
        if empleado_creador:
            encargado_turno = f"{empleado_creador.nombres} {empleado_creador.apellidosPater} {empleado_creador.apellidosMater}"
        else:
            encargado_turno = creador_auditoria_usuario.nombreUsuario
        
        #print(f"[DEBUG] Encargado de Turno (Auditor): {encargado_turno}")

        
        # Rol 2: Gerente de área (El Jefe del Gerente de la Tienda)
        gerente_tienda_usuario = auditoria.idTiendaFK.idGerenteFK 
        
        if gerente_tienda_usuario:
            #print(f"[DEBUG] Gerente de Tienda (Auditado): {gerente_tienda_usuario.nombreUsuario}")
            
            # Acceso directo al Jefe (precargado)
            gerente_area_usuario = gerente_tienda_usuario.idJefeFK 
            
            if gerente_area_usuario:
                empleado_gerente_area = gerente_area_usuario.idEmpleadoFK
                #print(f"[DEBUG] Gerente de Área (Jefe): {gerente_area_nombre}")

                if empleado_gerente_area:
                    gerente_area_nombre = f"{empleado_gerente_area.nombres} {empleado_gerente_area.apellidosPater} {empleado_gerente_area.apellidosMater}"
                else:
                    # Fallback si el Gerente de Área no tiene un Empleado linkeado
                    gerente_area_nombre = gerente_area_usuario.nombreUsuario

            else:
                # Si llega aquí, el 'idJefeFK' del Gte. de Tienda ES NULO en la BD.
                gerente_area_nombre = "NO ASIGNADO (Sin Jefe en BD)"
                print(f"[DEBUG] ERROR: El Gte. de Tienda '{gerente_tienda_usuario.nombreUsuario}' (ID: {gerente_tienda_usuario.pk}) no tiene idJefeFK.")
        else:
            gerente_area_nombre = "TIENDA SIN GERENTE ASIGNADO"
            print("[DEBUG] ERROR: La Tienda no tiene idGerenteFK.")

        
        # 1.2. OBTENER DETALLES (SIN REDUNDANCIA)
        # Usamos la consulta optimizada que carga las evidencias para el Anexo
        detalles_de_esta_auditoria = DetalleAuditoria.objects.filter(
            idAuditoriaFK=auditoria
        ).select_related(
            'idPreguntaFK', 'idPreguntaFK__idCategoriaFK'
        ).prefetch_related( 
            'archivos_adjuntos' # Carga las evidencias (usa el related_name correcto)
        ).order_by(
            'idPreguntaFK__idCategoriaFK__orden', 'idPreguntaFK__orden'
        )

        # 1.3. AGRUPAMIENTO Y CÁLCULO DE TOTALES
        categorias_agrupadas_dict = {}
        total_cumple = 0
        total_no_cumple = 0
        
        for detalle in detalles_de_esta_auditoria:
            if not detalle.idPreguntaFK or not detalle.idPreguntaFK.idCategoriaFK:
                print(f"[DEBUG] Omitiendo Detalle ID {detalle.pk}: Pregunta o Categoría faltante.")
                continue 

            categoria_obj = detalle.idPreguntaFK.idCategoriaFK
            categoria_key = categoria_obj.idCategoriaPK
            
            if detalle.verificacion:
                total_cumple += 1
            else:
                total_no_cumple += 1

            if categoria_key not in categorias_agrupadas_dict:
                categorias_agrupadas_dict[categoria_key] = {
                    'nombre': categoria_obj.nombreCategoria,
                    'orden': categoria_obj.orden,
                    'cumple_count': 0, 
                    'no_cumple_count': 0,
                    'detalles': []
                }
            
            if detalle.verificacion:
                categorias_agrupadas_dict[categoria_key]['cumple_count'] += 1
            else:
                categorias_agrupadas_dict[categoria_key]['no_cumple_count'] += 1
                
            categorias_agrupadas_dict[categoria_key]['detalles'].append(detalle)

        categorias_lista = sorted(list(categorias_agrupadas_dict.values()), key=lambda x: x['orden'])

        for cat in categorias_lista:
            total_cat = cat['cumple_count'] + cat['no_cumple_count']
            if total_cat > 0:
                cat['porcentaje'] = round((cat['cumple_count'] / total_cat) * 100)
            else:
                cat['porcentaje'] = 0

        # --- 2. PREPARACIÓN DEL CONTEXTO Y RENDERIZADO ---
        
        context = {
            'auditoria': auditoria,
            'gerente_area_nombre': gerente_area_nombre, 
            'encargado_turno': encargado_turno,
            'fecha_evaluacion': auditoria.fechaHora.strftime("%d/%m/%Y"), 
            'categorias_agrupadas': categorias_lista, 
            'detalles_auditoria': detalles_de_esta_auditoria, 
            'total_cumple': total_cumple,
            'total_no_cumple': total_no_cumple,
            'resultado_global': auditoria.resultado,    
            'request': request, 
            'media_root': media_root_uri,
        }

        # --- 3. GENERAR HTML Y CONVERTIR A BYTES ---
        html_content = render_to_string('html/reporte_auditoria.html', context)
        pdf_bytes = HTML(string=html_content, base_url=request.build_absolute_uri()).write_pdf()

        # --- 4. GUARDAR EN DISCO (Persistencia) ---
        
        tienda = auditoria.idTiendaFK
        marca_nombre, codigo_tienda = get_tienda_path_components(tienda)
        
        ahora = datetime.now()
        sub_path_guardado = os.path.join(
            marca_nombre, codigo_tienda, 'reportes', str(ahora.year), f"{ahora.month:02d}"
        )
        nombre_archivo_base = f"Reporte_Auditoria_{pk}_{ahora.strftime('%Y%m%d_%H%M%S')}.pdf"
        
        ruta_completa_guardado_dir = os.path.join(settings.MEDIA_ROOT, sub_path_guardado)
        ruta_completa_archivo = os.path.join(ruta_completa_guardado_dir, nombre_archivo_base)
        
        os.makedirs(os.path.dirname(ruta_completa_archivo), exist_ok=True)
        with open(ruta_completa_archivo, 'wb') as f:
            f.write(pdf_bytes)

        # --- 5. DEVOLVER RESPUESTA ---
        response = HttpResponse(pdf_bytes, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="{nombre_archivo_base}"' 

        return response

    # --- 6. MANEJO DE EXCEPCIONES ---
    except Auditoria.DoesNotExist:
        messages.error(request, "La auditoría no existe o no ha sido finalizada/calculada.")
        return redirect('panelauditorias')
        
    except AttributeError:
        messages.error(request, "Error de datos: La jerarquía, Empleado o Tienda no están asignados.")
        raise # Muestra el error detallado
    
    except Exception as e:
        messages.error(request, f"Ocurrió un error inesperado al generar el reporte: {e}")
        raise

@method_decorator(login_required, name='dispatch')
class AuditoriaCancelarAPIView(APIView):
    """
    Permite cancelar (eliminar) una auditoría en curso.
    """
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request, pk):
        try:
            auditoria = Auditoria.objects.get(
                pk=pk, 
                idGerenteFK=request.user.cuenta_usuario, 
                estado=True
            )
            
            # 2. Eliminar la auditoría (Esto borrará en cascada los DetalleAuditoria y Evidencias)
            auditoria.delete()
            
            return Response(
                {"mensaje": "Auditoría cancelada y eliminada correctamente."}, 
                status=status.HTTP_204_NO_CONTENT
            )

        except Auditoria.DoesNotExist:
            return Response(
                {"error": "No se puede cancelar. La auditoría no existe, no es tuya o ya fue finalizada."}, 
                status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            return Response(
                {"error": f"Error interno al cancelar: {str(e)}"}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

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
    
    # TODO: aquí se añadiría una verificación estricta 
    # de permisos, por ejemplo, usando un 'Custom Permission Class'.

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
        fechaVencimiento__gte=date.today()
    ).select_related('idEmpleadoFK', 'idEmpleadoFK__idTiendaFK').order_by('fechaVencimiento')

    empleados_con_carnet_vigente_ids = Carnet.objects.filter(
        idEmpleadoFK__idTiendaFK__idTiendaPK__in=tiendas_ids_list,
        fechaVencimiento__gte=date.today()
    ).values_list('idEmpleadoFK_id', flat=True).distinct()

    empleados_faltantes = Empleado.objects.filter(
    idTiendaFK_id__in=tiendas_ids_list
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
    queryset = Carnet.objects.all()
    serializer_class = CarnetSerializer
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = (MultiPartParser, FormParser)
    
    def perform_create(self, serializer):
        """
        Sobrescribe el guardado para inspeccionar los datos antes de la persistencia.
        """
        
        # 1. DEPURACIÓN: Imprime los datos validados en la terminal
        print("\n--- DEBUG: CARNET CREATE DATA ---")
        # Esto te dirá si 'idEmpleadoFK' está presente y qué valor tiene
        print(serializer.validated_data)
        print("---------------------------------\n")

        try:
            # 2. Ejecutar el guardado
            carnet = serializer.save()
            print(f"--- DEBUG: CARNET GUARDADO CON ÉXITO: PK={carnet.idCarnetPK} ---")
        
        except Exception as e:
            # 3. Capturar errores de base de datos (IntegrityError, etc.)
            print(f"--- DEBUG: ERROR FATAL EN BASE DE DATOS: {e} ---")
            
            # Lanzamos el error para que el cliente AJAX lo vea como un 500
            raise

# Vista para la EDICIÓN/ACTUALIZACIÓN (GET, PUT, PATCH)
class CarnetRetrieveUpdateAPIView(generics.RetrieveUpdateAPIView):
    queryset = Carnet.objects.all()
    serializer_class = CarnetSerializer
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = (MultiPartParser, FormParser) # Permite actualizar con nuevos archivos


