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
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from .models import Auditoria, DetalleAuditoria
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
@login_required(login_url='signin')
def panelAuditorias(request):
    """
    Panel principal. 
    Lógica de permisos:
    - Gerente de Área/Regional/Admin: Ve lista de tiendas y PUEDE seleccionar.
    - Gerente de Tienda/Asistente: Solo ve su tienda y NO PUEDE seleccionar otra.
    """
    try:
        usuario = Usuario.objects.select_related('idRolFK', 'idEmpleadoFK__idTiendaFK').get(user=request.user)
        rol_lower = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else "sin_rol"
        
        tiendas_disponibles = []
        permitir_seleccion = False # Flag para el template HTML
        
        # Roles con permiso de "Multitienda"
        roles_multi_tienda = ["gerente de área", "gerente regional", "administrador"]

        # CASO A: Gerente de Área / Admin (Selección habilitada)
        if rol_lower in roles_multi_tienda:
            permitir_seleccion = True
            
            if rol_lower == "administrador":
                sub_tiendas = Tienda.objects.all().order_by('codigoTienda')
            else:
                # Tiendas donde el Gerente de Tienda reporta a este usuario
                sub_tiendas = Tienda.objects.filter(idGerenteFK__idJefeFK=usuario).order_by('codigoTienda')
            
            # Llenamos la lista
            for t in sub_tiendas:
                tiendas_disponibles.append(t)
                
            # Si el Gerente de Área también tiene una tienda "base" asignada, la agregamos
            if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK:
                if usuario.idEmpleadoFK.idTiendaFK not in tiendas_disponibles:
                    tiendas_disponibles.insert(0, usuario.idEmpleadoFK.idTiendaFK)

        # CASO B: Gerente de Tienda / Asistente (Selección bloqueada)
        else:
            permitir_seleccion = False
            if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK:
                tiendas_disponibles.append(usuario.idEmpleadoFK.idTiendaFK)

        # Historial de Auditorías (Filtrado por las tiendas visibles)
        ids_tiendas = [t.idTiendaPK for t in tiendas_disponibles]
        historial = Auditoria.objects.filter(
            idTiendaFK__in=ids_tiendas
        ).select_related('idTiendaFK', 'idTipoFK', 'idGerenteFK').order_by('-fechaHora')[:50]

    except Usuario.DoesNotExist:
        messages.error(request, "Usuario no configurado.")
        return redirect('signin')

    return render(request, 'html/panel-auditorias.html', {
        'tiendas': tiendas_disponibles,
        'permitir_seleccion': permitir_seleccion, # Úsalo en el HTML para poner 'disabled' al select
        'auditorias': historial,
        'usuario_rol': rol_lower
    })

@login_required(login_url='signin')
def auditoriaResponder(request, pk):
    try:
        auditoria = Auditoria.objects.get(idAuditoriaPK=pk, estado=True)
        detalles_de_esta_auditoria = DetalleAuditoria.objects.filter(idAuditoriaFK=auditoria).select_related('idPreguntaFK','idPreguntaFK__idCategoriaFK').prefetch_related('archivos_adjuntos').order_by('idPreguntaFK__idCategoriaFK__orden', 'idPreguntaFK__orden')
        categorias_agrupadas_dict = {}
        for detalle in detalles_de_esta_auditoria:
            if not detalle.idPreguntaFK: continue
            cat = detalle.idPreguntaFK.idCategoriaFK
            cat_key = cat.idCategoriaPK
            if cat_key not in categorias_agrupadas_dict:
                categorias_agrupadas_dict[cat_key] = {'nombre': cat.nombreCategoria, 'orden': cat.orden, 'detalles': []}
            categorias_agrupadas_dict[cat_key]['detalles'].append(detalle)
        categorias_lista = sorted(list(categorias_agrupadas_dict.values()), key=lambda x: x['orden'])
    except Auditoria.DoesNotExist:
        messages.error(request, "La auditoría no existe o ya ha sido finalizada.")
        return redirect('panelauditorias') 
    return render(request, 'html/auditoria_form.html', {'auditoria': auditoria, 'categorias_agrupadas': categorias_lista})

@method_decorator(login_required, name='dispatch')
class AuditoriaAPIView(APIView):
    """
    Gestiona la creación y verificación. 
    Soporta selección explícita de tienda SOLO para Gerentes de Área.
    """
    permission_classes = [permissions.IsAuthenticated] 

    def get_usuario_y_tienda(self, request, tienda_id_param=None):
        """ 
        Helper inteligente:
        - Si es Gerente de Área: Permite elegir tienda_id_param.
        - Si es Gerente de Tienda/Asistente: IGNORA tienda_id_param y usa la asignada.
        """
        try:
            usuario = Usuario.objects.select_related('idEmpleadoFK__idTiendaFK', 'idRolFK').get(user=request.user)
        except Usuario.DoesNotExist:
            return None, None, "Perfil de usuario no encontrado."

        rol_lower = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else "sin_rol"
        roles_multi_tienda = ["gerente de área", "gerente regional", "administrador"]
        
        tienda_final = None

        # CASO A: Usuario Multitienda (Área/Regional/Admin)
        if rol_lower in roles_multi_tienda:
            if tienda_id_param:
                # Validamos que la tienda exista
                try:
                    tienda_final = Tienda.objects.get(pk=tienda_id_param)
                    # AQUÍ: Podrías añadir validación extra para ver si es subordinada real
                except Tienda.DoesNotExist:
                    return None, None, "Tienda seleccionada no válida."
            else:
                # Si no seleccionó nada, pero tiene tienda propia asignada, usamos esa (fallback)
                if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK:
                    tienda_final = usuario.idEmpleadoFK.idTiendaFK
                else:
                    return None, None, "Como Gerente de Área, debes seleccionar una tienda obligatoriamente."

        # CASO B: Usuario Tienda Única (Gerente Tienda/Asistente)
        else:
            # BLINDAJE: Ignoramos cualquier ID que mande el frontend y usamos la asignada
            if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK:
                tienda_final = usuario.idEmpleadoFK.idTiendaFK
            else:
                return None, None, "No tienes una tienda asignada para auditar."

        return usuario, tienda_final, None


    def get(self, request, *args, **kwargs):
        tienda_id = request.query_params.get('tienda_id')
        usuario, tienda, error = self.get_usuario_y_tienda(request, tienda_id)
        
        if error:
            # Si solo estamos consultando estado, devolvemos 404 limpio
            return Response({"mensaje": error}, status=status.HTTP_404_NOT_FOUND)

        auditoria_activa = Auditoria.objects.filter(idTiendaFK=tienda, estado=True).first()

        if auditoria_activa:
            return Response({'id': auditoria_activa.idAuditoriaPK, 'mensaje': 'Continuando auditoría activa.'}, status=status.HTTP_200_OK)
        else:
            return Response({"mensaje": "No hay auditoría activa."}, status=status.HTTP_404_NOT_FOUND)


    def post(self, request, *args, **kwargs):
        # 1. Resolver Tienda (Con lógica de permisos aplicada)
        tienda_id = request.data.get('idTiendaFK')
        usuario, tienda_asignada, error = self.get_usuario_y_tienda(request, tienda_id)
        
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)

        # 2. Configurar Tipo
        try:
            tipo_auditoria, _ = TipoAuditoria.objects.get_or_create(
                nombreTipo="Tolerancia Cero",
                defaults={'descripcion': 'Auditoría estándar estricta'}
            )
        except Exception:
            return Response({"error": "Error interno."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
        # 3. Preparar Datos
        data = request.data.copy()
        data['idTipoFK'] = tipo_auditoria.idTipoPK 
        # Forzamos la tienda correcta (esto evita que un asistente audite otra tienda)
        data['idTiendaFK'] = tienda_asignada.idTiendaPK 

        serializer = AuditoriaCreacionSerializer(data=data)
        if serializer.is_valid():
            try:
                auditoria = serializer.save(
                    idGerenteFK=usuario, 
                    idTiendaFK=tienda_asignada,
                    idTipoFK=tipo_auditoria
                )
                
                # Crear Detalles
                preguntas = settings.PREGUNTAS_CACHE if hasattr(settings, 'PREGUNTAS_CACHE') else None
                if not preguntas:
                    from .models import Pregunta
                    preguntas = Pregunta.objects.filter(estado=True)
                
                detalles_a_crear = [
                    DetalleAuditoria(
                        idAuditoriaFK=auditoria,
                        idPreguntaFK=p,
                        verificacion=2 # Default: No Cumple
                    ) for p in preguntas
                ]
                DetalleAuditoria.objects.bulk_create(detalles_a_crear)

                return Response({
                    "id": auditoria.idAuditoriaPK, 
                    "mensaje": f"Auditoría iniciada en {tienda_asignada.codigoTienda}."
                }, status=status.HTTP_201_CREATED)

            except Exception as e:
                return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

@method_decorator(login_required, name='dispatch')
class AuditoriaAPIView(APIView):
    """
    Gestiona la creación y verificación. 
    Soporta selección explícita de tienda para Gerentes de Área.
    """
    permission_classes = [permissions.IsAuthenticated] 

    def get_usuario_y_tienda(self, request, tienda_id_param=None):
        """ Helper para resolver la tienda según permisos """
        try:
            usuario = Usuario.objects.select_related('idEmpleadoFK__idTiendaFK').get(user=request.user)
        except Usuario.DoesNotExist:
            return None, None, "Perfil de usuario no encontrado."

        tienda_final = None

        # A. Si envían un ID específico (Gerente Área seleccionando tienda)
        if tienda_id_param:
            try:
                # Verificar que la tienda existe Y está bajo su jurisdicción
                # (Simplificado: si es Gte Área, permitimos. En prod estricto, filtrar por idJefeFK)
                tienda_final = Tienda.objects.get(pk=tienda_id_param)
            except Tienda.DoesNotExist:
                return None, None, "Tienda seleccionada no válida."
        
        # B. Si no envían ID, usamos la tienda propia (Gerente Tienda)
        elif usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK:
            tienda_final = usuario.idEmpleadoFK.idTiendaFK
        
        if not tienda_final:
            return None, None, "No se pudo determinar la tienda. Selecciona una."

        return usuario, tienda_final, None


    def get(self, request, *args, **kwargs):
        # Buscamos si hay auditoría activa para una tienda específica
        tienda_id = request.query_params.get('tienda_id')
        
        usuario, tienda, error = self.get_usuario_y_tienda(request, tienda_id)
        if error:
            # Si es solo un check de estado y no hay tienda, no es error crítico, solo no hay activa
            return Response({"mensaje": error}, status=status.HTTP_404_NOT_FOUND)

        auditoria_activa = Auditoria.objects.filter(idTiendaFK=tienda, estado=True).first()

        if auditoria_activa:
            return Response({'id': auditoria_activa.idAuditoriaPK, 'mensaje': 'Continuando auditoría activa.'}, status=status.HTTP_200_OK)
        else:
            return Response({"mensaje": "No hay auditoría activa."}, status=status.HTTP_404_NOT_FOUND)


    def post(self, request, *args, **kwargs):
        # 1. Obtener Tienda (del JSON o del usuario)
        tienda_id = request.data.get('idTiendaFK')
        usuario, tienda_asignada, error = self.get_usuario_y_tienda(request, tienda_id)
        
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)

        # 2. Configurar Tipo
        try:
            tipo_auditoria, _ = TipoAuditoria.objects.get_or_create(
                nombreTipo="Tolerancia Cero",
                defaults={'descripcion': 'Auditoría estándar estricta'}
            )
        except Exception:
            return Response({"error": "Error de configuración interna."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
        # 3. Preparar Datos
        data = request.data.copy()
        data['idTipoFK'] = tipo_auditoria.idTipoPK 
        # Forzamos el ID de la tienda resuelta para que el serializer no falle
        data['idTiendaFK'] = tienda_asignada.idTiendaPK 

        serializer = AuditoriaCreacionSerializer(data=data)
        if serializer.is_valid():
            try:
                # 4. Crear Auditoría
                auditoria = serializer.save(
                    idGerenteFK=usuario, 
                    idTiendaFK=tienda_asignada,
                    idTipoFK=tipo_auditoria
                )
                
                # 5. Generar las Preguntas (Detalles)
                # IMPORTANTE: Si tu serializer no crea los detalles automáticamente, hazlo aquí.
                # Asumo que NO lo hace, así que agregamos la lógica de población:
                preguntas = settings.PREGUNTAS_CACHE if hasattr(settings, 'PREGUNTAS_CACHE') else None
                if not preguntas:
                    from .models import Pregunta
                    preguntas = Pregunta.objects.filter(estado=True) # Solo preguntas activas
                
                detalles_a_crear = [
                    DetalleAuditoria(
                        idAuditoriaFK=auditoria,
                        idPreguntaFK=p,
                        verificacion=2 # Por defecto NO CUMPLE (Tolerancia Cero)
                    ) for p in preguntas
                ]
                DetalleAuditoria.objects.bulk_create(detalles_a_crear)

                return Response({
                    "id": auditoria.idAuditoriaPK, 
                    "mensaje": f"Auditoría iniciada en {tienda_asignada.codigoTienda}."
                }, status=status.HTTP_201_CREATED)

            except Exception as e:
                print(f"ERROR POST AUDITORIA: {e}")
                return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@method_decorator(login_required, name='dispatch')
class AuditoriaFinalizarAPIView(APIView):
    
    def post(self, request, pk):
        try:
            # Traemos también el Tipo de Auditoría
            auditoria = get_object_or_404(
                Auditoria.objects.select_related('idTipoFK'), 
                pk=pk, 
                estado=True
            )
        except Exception:
            return Response({"error": "No encontrada."}, status=status.HTTP_404_NOT_FOUND)

        try:
            with transaction.atomic():
                detalles = DetalleAuditoria.objects.filter(idAuditoriaFK=auditoria).select_related('idPreguntaFK').prefetch_related('archivos_adjuntos')
                
                # 1. Validación (Se mantiene igual)
                for detalle in detalles:
                    try:
                        detalle.full_clean()
                    except ValidationError as e:
                        raise ValidationError({"error": str(e)})
                    
                    requiere_foto = detalle.idPreguntaFK.requiereEvidencia
                    try: estado = int(detalle.verificacion) if detalle.verificacion else 0
                    except: estado = 0
                    
                    if requiere_foto and estado != 3: 
                        if not detalle.archivos_adjuntos.exists():
                             raise ValidationError({"error": f"Falta foto en: {detalle.idPreguntaFK.descripcionPregunta}"})
                
                # 2. CÁLCULO DE RESULTADO (CONDICIONAL)
                total_no_cumple = detalles.filter(verificacion=2).count()
                total_cumple = detalles.filter(verificacion=1).count()
                total_na = detalles.filter(verificacion=3).count()
                
                # Detectamos el tipo
                es_tolerancia_cero = auditoria.idTipoFK.nombreTipo.upper() == "TOLERANCIA CERO"
                
                print(f"📊 DEBUG: Tipo='{auditoria.idTipoFK.nombreTipo}', Fallas={total_no_cumple}")

                if es_tolerancia_cero:
                    # --- LÓGICA ESTRICTA ---
                    if total_no_cumple > 0:
                        puntaje = 0.00
                        print("⛔ TOLERANCIA CERO: Resultado forzado a 0%.")
                    else:
                        puntaje = 100.00
                else:
                    # --- LÓGICA PROMEDIO (Para otros tipos futuros) ---
                    total_evaluables = total_cumple + total_no_cumple
                    if total_evaluables > 0:
                        puntaje = (total_cumple / total_evaluables) * 100
                        puntaje = round(puntaje, 2)
                    else:
                        puntaje = 100.00 # Caso todo N/A
                    print(f"📈 CÁLCULO ESTÁNDAR: {puntaje}%")

                # 3. Guardar con Bypass
                Auditoria.objects.filter(pk=pk).update(
                    resultado=puntaje,
                    estado=False
                )
            
            return Response({
                "id": auditoria.idAuditoriaPK, 
                "resultado_final": puntaje,
                "mensaje": f"Finalizada. Score: {puntaje}%"
            }, status=status.HTTP_200_OK)

        except ValidationError as e:
            return Response(e.message_dict if hasattr(e, 'message_dict') else {"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class EvidenciaCreateAPIView(generics.CreateAPIView):
    """
    Sube una evidencia (foto) a Cloudinary y la asocia a un detalle.
    """
    queryset = Evidencia.objects.all()
    serializer_class = EvidenciaSerializer
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = (MultiPartParser, FormParser) 
    
    def perform_create(self, serializer):
        # Aquí el modelo Evidencia se encargará de llamar a 'comprimir_imagen_webp' 
        # en su método save(), subiendo el archivo optimizado a Cloudinary.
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
        # Carga optimizada
        auditoria = get_object_or_404(
            Auditoria.objects.select_related(
                'idTiendaFK', 
                'idTiendaFK__idGerenteFK', 
                'idTiendaFK__idGerenteFK__idJefeFK', # Traemos al Jefe (Gte. Área)
                'idTiendaFK__idGerenteFK__idJefeFK__idEmpleadoFK', # Traemos los datos personales del Jefe
                'idGerenteFK', 
                'idGerenteFK__idEmpleadoFK',
                'idTipoFK'
            ), 
            pk=pk, 
            resultado__isnull=False
        )
        
        # Detectar tipo de auditoría para lógica visual
        es_tolerancia_cero = auditoria.idTipoFK.nombreTipo.upper() == "TOLERANCIA CERO"

        # 1.1. LÓGICA DE ROLES (Restaurada)
        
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
            'archivos_adjuntos'
        ).order_by(
            'idPreguntaFK__idCategoriaFK__orden', 'idPreguntaFK__orden'
        )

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
                # Lógica Estricta: Si falla una, la categoría es 0%
                if cat['no_cumple_count'] > 0:
                    cat['porcentaje'] = 0 
                else:
                    cat['porcentaje'] = 100
            else:
                # Lógica Estándar (Promedio)
                if total_evaluables > 0:
                    cat['porcentaje'] = round((cat['cumple_count'] / total_evaluables) * 100)
                else:
                    cat['porcentaje'] = 100 # Neutral si todo es N/A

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
            'es_tolerancia_cero': es_tolerancia_cero # Pasamos el flag al template si quieres usarlo
        }

        # ... (Generación PDF y Cloudinary se mantiene igual) ...
        html_content = render_to_string('html/reporte_auditoria.html', context)
        pdf_bytes = HTML(string=html_content, base_url=request.build_absolute_uri()).write_pdf()
        
        tienda = auditoria.idTiendaFK
        from .utils import get_tienda_path_components
        marca, codigo = get_tienda_path_components(tienda)
        ahora = datetime.now()
        ruta_nube = f"{marca}/{codigo}/reportes/{ahora.year}/{ahora.month:02d}/Reporte_Auditoria_{pk}_{ahora.strftime('%Y%m%d_%H%M%S')}.pdf"
        
        if default_storage.exists(ruta_nube): default_storage.delete(ruta_nube)
        default_storage.save(ruta_nube, ContentFile(pdf_bytes))

        response = HttpResponse(pdf_bytes, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="Reporte_{pk}.pdf"' 
        return response

    except Exception as e:
        print(f"Error PDF: {e}")
        return redirect('panelauditorias')
      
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
    """
    Maneja el listado y creación de Carnets.
    Incluye depuración para evitar errores 500 por datos de usuario faltantes.
    """
    serializer_class = CarnetSerializer
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = (MultiPartParser, FormParser) # Para subir archivos

    def get_queryset(self):
        # Filtrar carnets según jurisdicción del usuario (lógica simplificada para ejemplo)
        return Carnet.objects.all()

    def create(self, request, *args, **kwargs):
        print(f"\n--- 🏥 DEBUG CARNET CREATE ---")
        print(f"Usuario: {request.user.username}")
        print(f"Datos recibidos: {request.data}")

        # 1. Validación de Usuario/Empleado (Causa #1 de Error 500)
        try:
            usuario = Usuario.objects.select_related('idEmpleadoFK').get(user=request.user)
            if not usuario.idEmpleadoFK:
                print("❌ ERROR: El usuario no tiene un empleado asociado.")
                return Response({"error": "Tu usuario no está vinculado a un empleado. Contacta a RRHH."}, status=status.HTTP_400_BAD_REQUEST)
            
            # (Opcional) Si el carnet es para sí mismo o para otros, aquí validarías permisos
            # Por ahora, asumimos que el frontend envía 'idEmpleadoFK' correcto o lo asignamos aquí
            
        except Usuario.DoesNotExist:
            print("❌ ERROR: No existe perfil de Usuario para este login.")
            return Response({"error": "Perfil de usuario no encontrado."}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            print(f"❌ ERROR INTERNO validando usuario: {e}")
            return Response({"error": f"Error interno de usuario: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # 2. Intentar guardar
        try:
            return super().create(request, *args, **kwargs)
        except ValidationError as e:
            print(f"❌ ERROR VALIDACIÓN DJANGO: {e}")
            return Response({"error": f"Datos inválidos: {e}"}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            # Este 'catch-all' evita que el servidor explote con error 500 HTML
            print(f"❌ ERROR CRÍTICO AL GUARDAR CARNET: {e}")
            import traceback
            traceback.print_exc() # Imprime el error completo en logs de Railway
            return Response({"error": f"Error desconocido al guardar: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

# Vista para la EDICIÓN/ACTUALIZACIÓN (GET, PUT, PATCH)
class CarnetRetrieveUpdateAPIView(generics.RetrieveUpdateAPIView):
    """
    Maneja ver, editar y borrar un carnet específico.
    """
    queryset = Carnet.objects.all()
    serializer_class = CarnetSerializer
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = (MultiPartParser, FormParser)

    def update(self, request, *args, **kwargs):
        print(f"\n--- 🏥 DEBUG CARNET UPDATE (ID: {kwargs.get('pk')}) ---")
        try:
            return super().update(request, *args, **kwargs)
        except Exception as e:
            print(f"❌ ERROR AL ACTUALIZAR CARNET: {e}")
            return Response({"error": f"No se pudo actualizar: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


