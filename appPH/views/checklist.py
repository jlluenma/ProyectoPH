import logging
from datetime import date

from django.shortcuts import get_object_or_404
from django.contrib.auth.decorators import login_required
from django.utils.decorators import method_decorator

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions, generics
from rest_framework.parsers import MultiPartParser, FormParser

from ..models import (Tienda, Empleado, Carnet, DetalleAuditoria,
                       ChecklistItem, ChecklistRespuesta, EvidenciaChecklist)
from ..serializers import ChecklistRespuestaSerializer, EvidenciaChecklistSerializer
from .helpers import get_tiendas_jurisdiccion

logger = logging.getLogger('appPH')


@method_decorator(login_required, name='dispatch')
class ChecklistRespuestaListAPIView(APIView):
    """
    GET /api/checklist/<detalle_pk>/
    Lista (o crea lazy) las respuestas del checklist para un DetalleAuditoria padre.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, detalle_pk):
        detalle = get_object_or_404(DetalleAuditoria, pk=detalle_pk)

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
        cumple=None,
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
    """
    permission_classes = [permissions.IsAuthenticated]

    def patch(self, request, pk):
        respuesta = get_object_or_404(
            ChecklistRespuesta.objects.select_related('idChecklistItemFK', 'idDetalleFK__idAuditoriaFK'),
            pk=pk
        )

        tiendas = get_tiendas_jurisdiccion(request.user)
        if respuesta.idDetalleFK.idAuditoriaFK.idTiendaFK_id not in tiendas:
            return Response({"error": "Sin permiso."}, status=status.HTTP_403_FORBIDDEN)

        item = respuesta.idChecklistItemFK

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
    todas = detalle.checklist_respuestas.all()
    # Ignorar las marcadas como "No Aplica" (cumple=None)
    aplicables = [r for r in todas if r.cumple is not None]
    if not aplicables:
        # Todas en No Aplica → padre queda pendiente (0), no bloquea cierre
        nueva_verificacion = 0
    else:
        todas_cumplen = all(r.cumple for r in aplicables)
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

        resultados.sort(key=lambda e: (
            e['vigente'],
            0 if not e['tiene_carnet'] else 1,
            e['fecha_vencimiento'] or '0000-00-00',
        ))

        return Response({
            'empleados': resultados,
            'todos_vigentes': todos_vigentes,
        })
