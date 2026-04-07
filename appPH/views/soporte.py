import logging
from django.utils import timezone

from django.shortcuts import redirect, render
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.paginator import Paginator

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status

from ..models import Usuario, Ticket
from ..serializers import TicketCreateSerializer, TicketListSerializer, AdminTicketUpdateSerializer

logger = logging.getLogger('appPH')


# ─── Page Views ────────────────────────────────────────────────────

@login_required(login_url='signin')
def panelSoporte(request):
    """Panel del usuario: ver sus tickets y crear nuevos."""
    try:
        usuario = Usuario.objects.select_related('idRolFK').get(user=request.user)
    except Usuario.DoesNotExist:
        return redirect('signin')

    if not usuario.tiene_permiso('soporte_crear'):
        messages.error(request, "No tienes permiso para acceder al soporte.")
        return redirect('home')

    # Filtros
    filtro_estado = request.GET.get('estado', '')
    filtro_categoria = request.GET.get('categoria', '')

    qs = Ticket.objects.filter(idUsuarioFK=usuario).order_by('-fechaCreacion')

    if filtro_estado:
        qs = qs.filter(estado=filtro_estado)
    if filtro_categoria:
        qs = qs.filter(categoria=filtro_categoria)

    paginator = Paginator(qs, 10)
    page = paginator.get_page(request.GET.get('page'))

    tickets_abiertos = Ticket.objects.filter(idUsuarioFK=usuario, estado='abierto').count()

    return render(request, 'html/soporte.html', {
        'tickets': page,
        'tickets_abiertos': tickets_abiertos,
        'filtro_estado': filtro_estado,
        'filtro_categoria': filtro_categoria,
        'categorias': Ticket.CATEGORIAS,
        'estados': Ticket.ESTADOS,
    })


@login_required(login_url='signin')
def admin_soporte(request):
    """Panel admin: gestionar todos los tickets."""
    try:
        usuario = Usuario.objects.select_related('idRolFK').get(user=request.user)
    except Usuario.DoesNotExist:
        return redirect('signin')

    if not usuario.tiene_permiso('soporte_gestionar'):
        messages.error(request, "No tienes permiso para gestionar tickets.")
        return redirect('home')

    # Filtros
    filtro_estado = request.GET.get('estado', '')
    filtro_categoria = request.GET.get('categoria', '')
    filtro_prioridad = request.GET.get('prioridad', '')

    qs = Ticket.objects.select_related('idUsuarioFK').order_by('-fechaCreacion')

    if filtro_estado:
        qs = qs.filter(estado=filtro_estado)
    if filtro_categoria:
        qs = qs.filter(categoria=filtro_categoria)
    if filtro_prioridad:
        qs = qs.filter(prioridad=filtro_prioridad)

    paginator = Paginator(qs, 20)
    page = paginator.get_page(request.GET.get('page'))

    tickets_abiertos = Ticket.objects.filter(estado='abierto').count()
    tickets_en_progreso = Ticket.objects.filter(estado='en_progreso').count()
    pendientes_count = Usuario.objects.filter(estado=False).count()

    return render(request, 'html/admin/soporte.html', {
        'active_section': 'soporte',
        'breadcrumb_title': 'Soporte',
        'tickets': page,
        'tickets_abiertos': tickets_abiertos,
        'tickets_en_progreso': tickets_en_progreso,
        'pendientes_count': pendientes_count,
        'filtro_estado': filtro_estado,
        'filtro_categoria': filtro_categoria,
        'filtro_prioridad': filtro_prioridad,
        'categorias': Ticket.CATEGORIAS,
        'estados': Ticket.ESTADOS,
        'prioridades': Ticket.PRIORIDADES,
    })


# ─── API Views ─────────────────────────────────────────────────────

class TicketCreateAPIView(APIView):
    """POST /api/soporte/ — Crear ticket de soporte."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            usuario = Usuario.objects.select_related('idRolFK').get(user=request.user)
        except Usuario.DoesNotExist:
            return Response({"error": "Usuario no encontrado."}, status=status.HTTP_403_FORBIDDEN)

        if not usuario.tiene_permiso('soporte_crear'):
            return Response({"error": "Sin permiso."}, status=status.HTTP_403_FORBIDDEN)

        serializer = TicketCreateSerializer(data=request.data)
        if serializer.is_valid():
            ticket = serializer.save(idUsuarioFK=usuario)
            logger.info("Usuario %s creó ticket #%d: %s", usuario.nombreUsuario, ticket.idTicketPK, ticket.asunto)
            return Response(TicketListSerializer(ticket).data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class TicketListAPIView(APIView):
    """GET /api/soporte/list/ — Listar tickets. Admins con soporte_gestionar ven todos."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            usuario = Usuario.objects.select_related('idRolFK').get(user=request.user)
        except Usuario.DoesNotExist:
            return Response({"error": "Usuario no encontrado."}, status=status.HTTP_403_FORBIDDEN)

        if usuario.tiene_permiso('soporte_gestionar'):
            tickets = Ticket.objects.select_related('idUsuarioFK').order_by('-fechaCreacion')
        else:
            tickets = Ticket.objects.filter(idUsuarioFK=usuario).order_by('-fechaCreacion')

        serializer = TicketListSerializer(tickets, many=True)
        return Response(serializer.data)


class AdminTicketUpdateAPIView(APIView):
    """PATCH /api/admin/soporte/<pk>/ — Admin: cambiar estado y/o responder ticket."""
    permission_classes = [IsAuthenticated]

    def patch(self, request, pk):
        try:
            admin_usuario = Usuario.objects.select_related('idRolFK').get(user=request.user)
        except Usuario.DoesNotExist:
            return Response({"error": "Usuario no encontrado."}, status=status.HTTP_403_FORBIDDEN)

        if not admin_usuario.tiene_permiso('soporte_gestionar'):
            return Response({"error": "Sin permiso."}, status=status.HTTP_403_FORBIDDEN)

        try:
            ticket = Ticket.objects.select_related('idUsuarioFK').get(idTicketPK=pk)
        except Ticket.DoesNotExist:
            return Response({"error": "Ticket no encontrado."}, status=status.HTTP_404_NOT_FOUND)

        serializer = AdminTicketUpdateSerializer(ticket, data=request.data, partial=True)
        if serializer.is_valid():
            nuevo_estado = serializer.validated_data.get('estado')
            if nuevo_estado in ('resuelto', 'cerrado') and not ticket.fechaCierre:
                serializer.validated_data['fechaCierre'] = timezone.now()

            serializer.save()
            logger.info(
                "Admin %s actualizó ticket #%d: %s",
                admin_usuario.nombreUsuario, pk, list(serializer.validated_data.keys())
            )
            return Response(TicketListSerializer(ticket).data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
