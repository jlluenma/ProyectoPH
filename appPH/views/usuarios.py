import logging

from django.shortcuts import redirect, render, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.utils.decorators import method_decorator
from django.contrib import messages
from django.http import HttpResponse
from django.views.generic.edit import UpdateView
from django.urls import reverse_lazy
from django.core.management import call_command

from rest_framework.response import Response
from rest_framework import status, permissions, generics

from ..models import Usuario
from ..serializers import UsuarioEstadoSerializer
from ..forms import UsuarioUpdateForm
from .helpers import get_tiendas_jurisdiccion

logger = logging.getLogger('appPH')


@login_required(login_url='signin')
def panelAprobacion(request):
    try:
        usuario = Usuario.objects.select_related('idRolFK').get(user=request.user)

        es_administrador = usuario.idRolFK.nombreRol.lower() == "administrador"
        puede_activar = usuario.tiene_permiso('usuario_editar')

    except Usuario.DoesNotExist:
        messages.error(request, "Tu perfil de usuario no existe.")
        return redirect('logout')

    if not (puede_activar or es_administrador):
        messages.error(request, "No tienes permiso para acceder al panel de aprobación de usuarios.")
        return redirect('home')

    usuarios_pendientes = Usuario.objects.filter(
        estado=False
    ).select_related('idRolFK', 'idEmpleadoFK').order_by('idUsuarioPK')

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

        if not es_admin:
            usuario_objetivo = self.get_object()
            tiendas_permitidas = get_tiendas_jurisdiccion(request.user)
            tienda_objetivo = getattr(usuario_objetivo.idEmpleadoFK, 'idTiendaFK_id', None) if usuario_objetivo.idEmpleadoFK else None

            if tienda_objetivo is not None:
                if tienda_objetivo not in tiendas_permitidas:
                    return Response({"error": "Sin permiso sobre este usuario."}, status=status.HTTP_403_FORBIDDEN)
            else:
                es_subordinado = usuario_objetivo.idJefeFK_id == solicitante.idUsuarioPK if usuario_objetivo.idJefeFK_id else False
                if not es_subordinado:
                    return Response({"error": "Sin permiso sobre este usuario."}, status=status.HTTP_403_FORBIDDEN)

        return super().update(request, *args, **kwargs)


@method_decorator(login_required(login_url='signin'), name='dispatch')
class UsuarioUpdateView(UpdateView):
    model = Usuario
    form_class = UsuarioUpdateForm
    template_name = 'html/usuario_editar.html'
    success_url = reverse_lazy('home')

    def get_object(self):
        return get_object_or_404(Usuario, user=self.request.user)

    def form_valid(self, form):
        messages.success(self.request, "Tus datos han sido actualizados exitosamente.")
        return super().form_valid(form)


@login_required
def run_migrations(request):
    if not request.user.is_superuser:
       return HttpResponse("Acceso denegado. Solo superusuarios.", status=403)
    try:
        from io import StringIO
        out = StringIO()
        call_command('migrate', stdout=out)
        return HttpResponse(f"<pre>Migraciones ejecutadas:\n{out.getvalue()}</pre>")
    except Exception as e:
        logger.error(f"Error en migración remota: {e}")
        return HttpResponse("Error al ejecutar migraciones.", status=500)
