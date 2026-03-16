import logging
from datetime import timedelta

from django.shortcuts import redirect, render, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.utils.decorators import method_decorator
from django.db import transaction
from django.contrib import messages
from django.utils import timezone
from django.conf import settings
from django.core.paginator import Paginator
from django.forms import ValidationError

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions, generics
from rest_framework.parsers import MultiPartParser, FormParser

from ..models import (Usuario, Tienda, Auditoria, DetalleAuditoria, Evidencia,
                       TipoAuditoria, Pregunta)
from ..serializers import (EvidenciaSerializer, DetalleAuditoriaSerializer,
                            AuditoriaCreacionSerializer)
from .helpers import get_tiendas_jurisdiccion, check_and_expire_audit

logger = logging.getLogger('appPH')


@login_required(login_url='signin')
def panelAuditorias(request):
    try:
        # --- CLEANUP AUTOMÁTICO (24H) ---
        tiempo_limite = timezone.now() - timedelta(hours=24)
        Auditoria.objects.filter(estado=True, fechaHora__lt=tiempo_limite).delete()

        usuario = Usuario.objects.select_related('idRolFK', 'idEmpleadoFK__idTiendaFK').get(user=request.user)
        rol_lower = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else "sin_rol"

        tiendas_disponibles = []
        permitir_seleccion = False

        roles_multi_tienda = ["gerente de área", "gerente regional", "administrador"]

        if rol_lower in roles_multi_tienda:
            permitir_seleccion = True
            if rol_lower == "administrador":
                sub_tiendas = Tienda.objects.filter(estado=True).order_by('codigoTienda')
            else:
                sub_tiendas = Tienda.objects.filter(idGerenteFK__idJefeFK=usuario, estado=True).order_by('codigoTienda')

            for t in sub_tiendas:
                tiendas_disponibles.append(t)

            if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK and usuario.idEmpleadoFK.idTiendaFK.estado:
                if usuario.idEmpleadoFK.idTiendaFK not in tiendas_disponibles:
                    tiendas_disponibles.insert(0, usuario.idEmpleadoFK.idTiendaFK)

        else:
            permitir_seleccion = False
            if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK and usuario.idEmpleadoFK.idTiendaFK.estado:
                tiendas_disponibles.append(usuario.idEmpleadoFK.idTiendaFK)

        ids_tiendas = [t.idTiendaPK for t in tiendas_disponibles]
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

        if auditoria_activa:
            expirada = check_and_expire_audit(auditoria_activa)
            if expirada:
                auditoria_activa = None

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

        auditoria_existente = Auditoria.objects.filter(idTiendaFK=tienda_asignada, estado=True).first()
        if auditoria_existente:
            expirada = check_and_expire_audit(auditoria_existente)

            if not expirada:
                return Response({
                    "error": "Ya existe una auditoría en curso para esta tienda. Debe finalizarla o cancelarla antes de iniciar otra."
                }, status=status.HTTP_400_BAD_REQUEST)

        data = request.data.copy()

        try:
            with transaction.atomic():
                auditoria = Auditoria.objects.create(
                    idGerenteFK=usuario,
                    idTiendaFK=tienda_asignada,
                    idTipoFK=tipo_auditoria,
                    observaciones=data.get('observaciones', '')
                )

                cant_preguntas_existentes = DetalleAuditoria.objects.filter(idAuditoriaFK=auditoria).count()

                if cant_preguntas_existentes > 0:
                    logger.debug(f"{cant_preguntas_existentes} preguntas ya existen. Saltando creación manual.")
                else:
                    logger.debug("Creando preguntas manualmente...")
                    preguntas = settings.PREGUNTAS_CACHE if hasattr(settings, 'PREGUNTAS_CACHE') else None
                    if not preguntas:
                        preguntas = Pregunta.objects.filter(
                            estado=True,
                            idCategoriaFK__idTipoAuditoriaFK=tipo_auditoria
                        )

                    detalles_a_crear = [
                        DetalleAuditoria(
                            idAuditoriaFK=auditoria,
                            idPreguntaFK=p,
                            verificacion=0
                        ) for p in preguntas
                    ]

                    DetalleAuditoria.objects.bulk_create(detalles_a_crear, ignore_conflicts=True)

                logger.info(f"AUDITORÍA CREADA: ID=[{auditoria.idAuditoriaPK}] Tienda=[{auditoria.idTiendaFK.codigoTienda}] por Usuario=[{request.user.username}]")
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

            tiendas = get_tiendas_jurisdiccion(request.user)
            if auditoria.idTiendaFK_id not in tiendas:
                return Response({"error": "Sin permiso."}, status=status.HTTP_403_FORBIDDEN)

            if not auditoria.estado:
                return Response(
                    {"error": "Esta auditoría ya fue finalizada anteriormente."},
                    status=status.HTTP_400_BAD_REQUEST
                )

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
                            for resp in respuestas_cl:
                                if resp.cumple is None:
                                    continue
                                item = resp.idChecklistItemFK
                                if item.requiereEvidencia and not resp.evidencias_checklist.exists():
                                    raise ValidationError({"error": f"Falta evidencia en checklist: {item.descripcion}"})
                                if item.requiereFecha and not resp.fecha:
                                    raise ValidationError({"error": f"Falta fecha en checklist: {item.descripcion}"})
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

            es_propietario = auditoria.idGerenteFK.user == request.user

            tiene_permiso_jerarquico = False
            if hasattr(request.user, 'cuenta_usuario'):
                tiene_permiso_jerarquico = request.user.cuenta_usuario.tiene_permiso('auditoria_editar')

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
def historialAuditorias(request):

    # --- PASO 1: OBTENER USUARIO Y ROL ---
    try:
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
    tiendas_permitidas_ids = set()

    if rol_nombre in ["gerente de tienda", "asistente gerencial"]:
        if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK:
            tienda_propia_id = usuario.idEmpleadoFK.idTiendaFK.idTiendaPK
            tiendas_permitidas_ids.add(tienda_propia_id)
            logger.debug(f"Acceso Gte. Tienda. Tienda: {tienda_propia_id}")
        else:
            messages.warning(request, "No tienes una tienda asignada en tu perfil de empleado.")

    elif rol_nombre in ["gerente de área", "gerente regional"]:
        tiendas_subordinadas = Tienda.objects.filter(
            idGerenteFK__idJefeFK=usuario
        ).values_list('idTiendaPK', flat=True)

        tiendas_permitidas_ids.update(tiendas_subordinadas)
        logger.debug(f"Acceso Gte. Área. Tiendas: {list(tiendas_permitidas_ids)}")

    elif rol_nombre == "administrador":
        tiendas_permitidas_ids.update(
            Tienda.objects.values_list('idTiendaPK', flat=True)
        )
        logger.debug("Acceso Administrador. Todas las tiendas.")


    # --- PASO 3: FILTRAR AUDITORÍAS BASADO EN LA JURISDICCIÓN ---
    auditorias_historial = Auditoria.objects.filter(
        idTiendaFK__in=list(tiendas_permitidas_ids),
        estado=False,
        resultado__isnull=False
    ).select_related(
        'idTiendaFK', 'idTipoFK', 'idGerenteFK'
    )

    # --- FILTROS ---
    filtro_tienda = request.GET.get('tienda', '')
    filtro_tipo = request.GET.get('tipo', '')

    if filtro_tienda:
        auditorias_historial = auditorias_historial.filter(idTiendaFK__codigoTienda=filtro_tienda)
    if filtro_tipo:
        auditorias_historial = auditorias_historial.filter(idTipoFK_id=filtro_tipo)

    auditorias_historial = auditorias_historial.order_by('-fechaHora')

    # --- PAGINACIÓN ---
    paginator = Paginator(auditorias_historial, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    # --- AJAX (Ver más) ---
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return render(request, 'html/partials/auditoria_rows.html', {
            'auditorias': page_obj
        })

    tiendas_para_filtro = Tienda.objects.filter(
        idTiendaPK__in=tiendas_permitidas_ids
    ).order_by('codigoTienda')
    tipos_auditoria = TipoAuditoria.objects.all().order_by('nombreTipo')

    return render(request, 'html/historial-auditorias.html', {
        'auditorias': page_obj,
        'tiendas_codigos': list(tiendas_para_filtro.values_list('codigoTienda', flat=True)),
        'tiendas_para_filtro': tiendas_para_filtro,
        'tipos_auditoria': tipos_auditoria,
        'filtro_tienda': filtro_tienda,
        'filtro_tipo': filtro_tipo,
        'total_pages': paginator.num_pages,
    })
