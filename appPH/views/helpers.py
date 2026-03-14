import math
import logging
from datetime import timedelta

from django.utils import timezone

from ..models import Usuario, Tienda, Auditoria

logger = logging.getLogger('appPH')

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

        Auditoria.objects.filter(pk=auditoria.pk).update(
            estado=False,
            observaciones=(auditoria.observaciones or "") + " [CERRADA AUTOMÁTICAMENTE POR TIEMPO EXCEDIDO]"
        )
        return True

    return False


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
        '<circle cx="0" cy="0" r="100" fill="#f3f4f6" />'
    ]

    start_angle = 0
    for label, value in data.items():
        if value == 0: continue

        fraction = value / total
        angle = fraction * 360
        end_angle = start_angle + angle

        x1 = 100 * math.cos(math.radians(start_angle - 90))
        y1 = 100 * math.sin(math.radians(start_angle - 90))
        x2 = 100 * math.cos(math.radians(end_angle - 90))
        y2 = 100 * math.sin(math.radians(end_angle - 90))

        large_arc_flag = 1 if angle > 180 else 0

        if fraction == 1:
             path = f'<circle cx="0" cy="0" r="100" fill="{colors.get(label, "#000")}" />'
        else:
             path = f'<path d="M 0 0 L {x1} {y1} A 100 100 0 {large_arc_flag} 1 {x2} {y2} Z" fill="{colors.get(label, "#000")}" stroke="white" stroke-width="2"/>'

        svg_parts.append(path)
        start_angle = end_angle

    svg_parts.append('</svg>')
    return "".join(svg_parts)
