import io
import logging
from datetime import datetime, date, timedelta

from django.shortcuts import get_object_or_404, redirect
from django.template.loader import render_to_string
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.conf import settings as app_settings
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile

from weasyprint import HTML

from ..models import Usuario, Tienda, Auditoria, DetalleAuditoria, Empleado
from ..utils import get_tienda_path_components
from .helpers import generate_pie_chart_svg

logger = logging.getLogger('appPH')


@login_required
def generar_reporte_pdf(request, pk):
    try:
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
                pass

        # --- Generar el PDF por primera vez ---
        es_tolerancia_cero = auditoria.idTipoFK.nombreTipo.upper() == "TOLERANCIA CERO"

        # 1.1. LÓGICA DE ROLES
        creador_auditoria_usuario = auditoria.idGerenteFK
        empleado_creador = creador_auditoria_usuario.idEmpleadoFK
        if empleado_creador:
            encargado_turno = f"{empleado_creador.nombres} {empleado_creador.apellidosPater}"
        else:
            encargado_turno = creador_auditoria_usuario.nombreUsuario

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

        # --- 4. SUBIR A CLOUDINARY (no bloquea la entrega del PDF) ---
        try:
            CLOUDINARY_MAX_SIZE = 10 * 1024 * 1024  # 10 MB

            tienda = auditoria.idTiendaFK
            marca, codigo = get_tienda_path_components(tienda)
            ahora = datetime.now()
            public_id = f"{marca}/{codigo}/reportes/{ahora.year}/{ahora.month:02d}/Reporte_Auditoria_{pk}.pdf"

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
                default_storage.save(public_id, ContentFile(pdf_bytes))
                url_publica = request.build_absolute_uri(f'{app_settings.MEDIA_URL}{public_id}')
                Auditoria.objects.filter(pk=pk).update(rutaArchivo=url_publica)
        except Exception as e:
            logger.warning(f"No se pudo cachear PDF auditoría {pk}: {e}")

        response = HttpResponse(pdf_bytes, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="Reporte_{pk}.pdf"'
        return response

    except Exception as e:
        logger.error(f"Error generando PDF para auditoría {pk}: {e}")
        return redirect('panelauditorias')


@login_required(login_url='signin')
def generar_reporte_carnets_pdf(request):
    import weasyprint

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

    tiendas = Tienda.objects.filter(pk__in=tiendas_ids_jurisdiccion).prefetch_related(
        'empleado_set', 'empleado_set__documento_carnet'
    )

    hoy = date.today()
    limite_por_vencer = hoy + timedelta(days=30)

    conteo = {'vigente': 0, 'por_vencer': 0, 'vencido': 0, 'no_registrado': 0}
    reporte_tiendas = []
    total_empleados = 0

    for tienda in tiendas:
        store_stats = {'vigente': 0, 'por_vencer': 0, 'vencido': 0, 'no_registrado': 0}
        empleados_data = []
        for emp in tienda.empleado_set.all():
            if not emp.estado: continue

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

        priority_map = {'no_registrado': 0, 'vencido': 1, 'por_vencer': 2, 'vigente': 3}
        empleados_data.sort(key=lambda x: (
            priority_map.get(x['status_slug'], 99),
            x['fecha_vencimiento'] or date.max,
            x['nombre_completo']
        ))

        total_store = len(empleados_data)
        summary_rows = []
        if total_store > 0:
             display_order = [
                 ('vigente', 'OK', '#059669'),
                 ('por_vencer', 'POR VENCER', '#d97706'),
                 ('vencido', 'VENCIDO', '#dc2626'),
                 ('no_registrado', 'NO REGISTRADO', '#dc2626')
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

    porcentajes = {}
    if total_empleados > 0:
        for k, v in conteo.items():
            porcentajes[k] = round((v / total_empleados) * 100, 1)

    chart_svg = generate_pie_chart_svg(conteo)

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
