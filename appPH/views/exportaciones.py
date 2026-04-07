import logging
from datetime import date, timedelta
from io import BytesIO

from django.http import HttpResponse
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect
from django.contrib import messages

import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

from ..models import (
    Usuario, Tienda, Auditoria, DetalleAuditoria, Empleado, Carnet,
)
from .helpers import get_tiendas_jurisdiccion

logger = logging.getLogger('appPH')

# ──────────────────────────────────────────────
# Estilos compartidos
# ──────────────────────────────────────────────

_THIN_BORDER = Border(
    left=Side(style='thin'),
    right=Side(style='thin'),
    top=Side(style='thin'),
    bottom=Side(style='thin'),
)

_HEADER_FONT = Font(name='Calibri', bold=True, size=11, color='FFFFFF')
_HEADER_FILL = PatternFill(start_color='D7000F', end_color='D7000F', fill_type='solid')
_HEADER_ALIGN = Alignment(horizontal='center', vertical='center', wrap_text=True)

_CELL_FONT = Font(name='Calibri', size=10)
_CELL_ALIGN = Alignment(vertical='center', wrap_text=True)
_CENTER_ALIGN = Alignment(horizontal='center', vertical='center')

_GREEN_FILL = PatternFill(start_color='D5F5E3', end_color='D5F5E3', fill_type='solid')
_YELLOW_FILL = PatternFill(start_color='FEF9C3', end_color='FEF9C3', fill_type='solid')
_RED_FILL = PatternFill(start_color='FECACA', end_color='FECACA', fill_type='solid')
_GRAY_FILL = PatternFill(start_color='F3F4F6', end_color='F3F4F6', fill_type='solid')

_TITLE_FONT = Font(name='Calibri', bold=True, size=14, color='D7000F')
_SUBTITLE_FONT = Font(name='Calibri', bold=True, size=11, color='374151')


def _apply_header_row(ws, row_num, headers):
    """Aplica estilo de encabezado a una fila."""
    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=row_num, column=col_idx, value=header)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = _HEADER_ALIGN
        cell.border = _THIN_BORDER


def _apply_data_cell(ws, row_num, col_idx, value, center=False):
    """Escribe una celda con estilo estándar."""
    cell = ws.cell(row=row_num, column=col_idx, value=value)
    cell.font = _CELL_FONT
    cell.alignment = _CENTER_ALIGN if center else _CELL_ALIGN
    cell.border = _THIN_BORDER
    return cell


def _auto_column_widths(ws, min_width=10, max_width=50):
    """Ajusta el ancho de columnas basado en el contenido."""
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            if cell.value:
                cell_len = len(str(cell.value))
                if cell_len > max_len:
                    max_len = cell_len
        adjusted = min(max(max_len + 2, min_width), max_width)
        ws.column_dimensions[col_letter].width = adjusted


def _build_response(wb, filename):
    """Convierte un workbook a HttpResponse para descarga."""
    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


# ──────────────────────────────────────────────
# 1. EXPORTAR AUDITORÍA INDIVIDUAL
# ──────────────────────────────────────────────

@login_required(login_url='signin')
def exportar_auditoria_excel(request, pk):
    """Genera un Excel con el detalle de una auditoría finalizada."""
    try:
        tiendas = get_tiendas_jurisdiccion(request.user)
        auditoria = Auditoria.objects.select_related(
            'idTiendaFK', 'idGerenteFK', 'idGerenteFK__idEmpleadoFK',
            'idTipoFK', 'idTiendaFK__idGerenteFK',
            'idTiendaFK__idGerenteFK__idJefeFK',
            'idTiendaFK__idGerenteFK__idJefeFK__idEmpleadoFK',
        ).get(pk=pk, resultado__isnull=False)

        if auditoria.idTiendaFK_id not in tiendas:
            messages.error(request, "Sin permiso para esta auditoría.")
            return redirect('historial_auditorias')

    except Auditoria.DoesNotExist:
        messages.error(request, "Auditoría no encontrada.")
        return redirect('historial_auditorias')

    detalles = DetalleAuditoria.objects.filter(
        idAuditoriaFK=auditoria
    ).select_related(
        'idPreguntaFK', 'idPreguntaFK__idCategoriaFK'
    ).order_by('idPreguntaFK__idCategoriaFK__orden', 'idPreguntaFK__orden')

    # Datos del encabezado
    encargado = auditoria.idGerenteFK
    emp_encargado = encargado.idEmpleadoFK
    nombre_encargado = f"{emp_encargado.nombres} {emp_encargado.apellidosPater}" if emp_encargado else encargado.nombreUsuario

    gerente_tienda = auditoria.idTiendaFK.idGerenteFK
    nombre_ga = "NO ASIGNADO"
    if gerente_tienda and gerente_tienda.idJefeFK:
        emp_ga = gerente_tienda.idJefeFK.idEmpleadoFK
        nombre_ga = f"{emp_ga.nombres} {emp_ga.apellidosPater}" if emp_ga else gerente_tienda.idJefeFK.nombreUsuario

    es_tc = auditoria.idTipoFK.nombreTipo.upper() == "TOLERANCIA CERO"

    wb = openpyxl.Workbook()

    # ── HOJA: RESUMEN ──
    ws_resumen = wb.active
    ws_resumen.title = 'RESUMEN'

    ws_resumen.cell(row=1, column=2, value=auditoria.idTiendaFK.codigoTienda).font = Font(name='Calibri', bold=True, size=16, color='D7000F')
    ws_resumen.cell(row=2, column=4, value='CANTIDAD DE PUNTOS EVALUADOS:').font = _SUBTITLE_FONT

    total_cumple = detalles.filter(verificacion=1).count()
    total_no_cumple = detalles.filter(verificacion=2).count()
    total_na = detalles.filter(verificacion=3).count()
    total_evaluados = total_cumple + total_no_cumple

    ws_resumen.cell(row=2, column=5, value=total_evaluados).font = Font(bold=True, size=11)
    ws_resumen.cell(row=3, column=4, value='RESULTADO:').font = _SUBTITLE_FONT
    ws_resumen.cell(row=3, column=5, value=float(auditoria.resultado) / 100).font = Font(bold=True, size=11)
    ws_resumen.cell(row=3, column=5).number_format = '0.00%'
    ws_resumen.cell(row=4, column=4, value='Evaluación realizada el día').font = _SUBTITLE_FONT
    ws_resumen.cell(row=4, column=5, value=auditoria.fechaHora.strftime('%d/%m/%Y')).font = Font(bold=True, size=11)

    # Tabla resumen por categoría
    row = 6
    _apply_header_row(ws_resumen, row, ['', 'CATEGORÍA', 'CUMPLE', 'NO CUMPLE', '% CUMPLIMIENTO'])
    row += 1

    categorias = {}
    for d in detalles:
        if not d.idPreguntaFK or not d.idPreguntaFK.idCategoriaFK:
            continue
        cat = d.idPreguntaFK.idCategoriaFK
        key = cat.idCategoriaPK
        if key not in categorias:
            categorias[key] = {'nombre': cat.nombreCategoria, 'orden': cat.orden, 'cumple': 0, 'no_cumple': 0, 'na': 0}
        if d.verificacion == 1:
            categorias[key]['cumple'] += 1
        elif d.verificacion == 2:
            categorias[key]['no_cumple'] += 1
        elif d.verificacion == 3:
            categorias[key]['na'] += 1

    for cat_data in sorted(categorias.values(), key=lambda x: x['orden']):
        cat_total = cat_data['cumple'] + cat_data['no_cumple']
        if es_tc:
            pct = 0 if cat_data['no_cumple'] > 0 else (1 if cat_total > 0 else None)
        else:
            pct = cat_data['cumple'] / cat_total if cat_total > 0 else None

        _apply_data_cell(ws_resumen, row, 1, '')
        _apply_data_cell(ws_resumen, row, 2, cat_data['nombre'])
        _apply_data_cell(ws_resumen, row, 3, cat_data['cumple'], center=True)
        _apply_data_cell(ws_resumen, row, 4, cat_data['no_cumple'], center=True)
        pct_cell = _apply_data_cell(ws_resumen, row, 5, pct, center=True)
        if pct is not None:
            pct_cell.number_format = '0.00%'
            if pct >= 0.8:
                pct_cell.fill = _GREEN_FILL
            elif pct >= 0.5:
                pct_cell.fill = _YELLOW_FILL
            else:
                pct_cell.fill = _RED_FILL
        row += 1

    # Fila total
    total_pct = float(auditoria.resultado) / 100
    _apply_data_cell(ws_resumen, row, 1, '')
    cell_total = _apply_data_cell(ws_resumen, row, 2, 'TOTAL')
    cell_total.font = Font(name='Calibri', bold=True, size=11)
    _apply_data_cell(ws_resumen, row, 3, total_cumple, center=True).font = Font(bold=True)
    _apply_data_cell(ws_resumen, row, 4, total_no_cumple, center=True).font = Font(bold=True)
    pct_total = _apply_data_cell(ws_resumen, row, 5, total_pct, center=True)
    pct_total.font = Font(bold=True)
    pct_total.number_format = '0.00%'

    _auto_column_widths(ws_resumen)

    # ── HOJA: EVALUACION ──
    ws_eval = wb.create_sheet('EVALUACION')

    # Encabezado informativo
    ws_eval.cell(row=1, column=1, value=f'FORMATO PARA EVALUACIÓN {auditoria.idTipoFK.nombreTipo.upper()}').font = _TITLE_FONT
    ws_eval.cell(row=3, column=1, value='AUDITOR').font = _SUBTITLE_FONT
    ws_eval.cell(row=3, column=3, value=nombre_encargado)
    ws_eval.cell(row=4, column=1, value='FECHA').font = _SUBTITLE_FONT
    ws_eval.cell(row=4, column=3, value=auditoria.fechaHora.strftime('%d/%m/%Y'))
    ws_eval.cell(row=5, column=1, value='GERENTE DE ÁREA').font = _SUBTITLE_FONT
    ws_eval.cell(row=5, column=3, value=nombre_ga)
    ws_eval.cell(row=6, column=1, value='TIENDA').font = _SUBTITLE_FONT
    ws_eval.cell(row=6, column=3, value=auditoria.idTiendaFK.codigoTienda)

    headers_eval = [
        'CATEGORÍA', 'N°', 'PUNTO A REVISAR', 'CUMPLIMIENTO', 'COMENTARIOS'
    ]
    row = 8
    _apply_header_row(ws_eval, row, headers_eval)
    row += 1

    VERIF_MAP = {1: 'CUMPLE', 2: 'NO CUMPLE', 3: 'NO APLICA', 0: 'SIN RESPUESTA'}
    VERIF_FILL = {1: _GREEN_FILL, 2: _RED_FILL, 3: _GRAY_FILL}

    orden_en_cat = {}
    for d in detalles:
        if not d.idPreguntaFK:
            continue
        cat_name = d.idPreguntaFK.idCategoriaFK.nombreCategoria if d.idPreguntaFK.idCategoriaFK else ''
        _apply_data_cell(ws_eval, row, 1, cat_name)

        cat_key = d.idPreguntaFK.idCategoriaFK_id if d.idPreguntaFK.idCategoriaFK else 0
        orden_en_cat[cat_key] = orden_en_cat.get(cat_key, 0) + 1
        _apply_data_cell(ws_eval, row, 2, orden_en_cat[cat_key], center=True)

        _apply_data_cell(ws_eval, row, 3, d.idPreguntaFK.descripcionPregunta)
        cumpl_cell = _apply_data_cell(ws_eval, row, 4, VERIF_MAP.get(d.verificacion, ''), center=True)
        if d.verificacion in VERIF_FILL:
            cumpl_cell.fill = VERIF_FILL[d.verificacion]
        _apply_data_cell(ws_eval, row, 5, d.detalle or '')
        row += 1

    # Ajustar anchos
    ws_eval.column_dimensions['A'].width = 30
    ws_eval.column_dimensions['B'].width = 6
    ws_eval.column_dimensions['C'].width = 60
    ws_eval.column_dimensions['D'].width = 16
    ws_eval.column_dimensions['E'].width = 40

    filename = f"Auditoria_{auditoria.idTiendaFK.codigoTienda}_{auditoria.fechaHora.strftime('%Y%m%d')}.xlsx"
    return _build_response(wb, filename)


# ──────────────────────────────────────────────
# 2. EXPORTAR HISTORIAL DE AUDITORÍAS
# ──────────────────────────────────────────────

@login_required(login_url='signin')
def exportar_historial_excel(request):
    """Genera un Excel con el listado de auditorías finalizadas del usuario."""
    tiendas = get_tiendas_jurisdiccion(request.user)
    if not tiendas:
        messages.warning(request, "No tienes tiendas bajo tu jurisdicción.")
        return redirect('historial_auditorias')

    qs = Auditoria.objects.filter(
        idTiendaFK_id__in=tiendas,
        estado=False,
        resultado__isnull=False,
    ).select_related(
        'idTiendaFK', 'idTipoFK', 'idGerenteFK', 'idGerenteFK__idEmpleadoFK',
    ).order_by('-fechaHora')

    # Aplicar mismos filtros que el historial web
    filtro_tienda = request.GET.get('tienda', '')
    filtro_tipo = request.GET.get('tipo', '')
    if filtro_tienda:
        qs = qs.filter(idTiendaFK__codigoTienda=filtro_tienda)
    if filtro_tipo:
        qs = qs.filter(idTipoFK_id=filtro_tipo)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Historial Auditorías'

    ws.cell(row=1, column=1, value='Historial de Auditorías').font = _TITLE_FONT
    ws.cell(row=2, column=1, value=f'Generado: {date.today().strftime("%d/%m/%Y")}').font = _SUBTITLE_FONT

    headers = ['Tienda', 'Tipo', 'Fecha', 'Versión', 'Resultado', 'Auditor']
    _apply_header_row(ws, 4, headers)

    row = 5
    for a in qs:
        emp = a.idGerenteFK.idEmpleadoFK
        auditor = f"{emp.nombres} {emp.apellidosPater}" if emp else a.idGerenteFK.nombreUsuario

        _apply_data_cell(ws, row, 1, a.idTiendaFK.codigoTienda)
        _apply_data_cell(ws, row, 2, a.idTipoFK.nombreTipo)
        _apply_data_cell(ws, row, 3, a.fechaHora.strftime('%d/%m/%Y'))
        _apply_data_cell(ws, row, 4, a.version, center=True)

        pct_cell = _apply_data_cell(ws, row, 5, float(a.resultado) / 100, center=True)
        pct_cell.number_format = '0.00%'
        pct = float(a.resultado) / 100
        if pct >= 0.8:
            pct_cell.fill = _GREEN_FILL
        elif pct >= 0.5:
            pct_cell.fill = _YELLOW_FILL
        else:
            pct_cell.fill = _RED_FILL

        _apply_data_cell(ws, row, 6, auditor)
        row += 1

    _auto_column_widths(ws)

    filename = f"Historial_Auditorias_{date.today().strftime('%Y%m%d')}.xlsx"
    return _build_response(wb, filename)


# ──────────────────────────────────────────────
# 3. EXPORTAR CARNETS DE SANIDAD
# ──────────────────────────────────────────────

@login_required(login_url='signin')
def exportar_carnets_excel(request):
    """
    Genera un Excel con 2 hojas (Resumen + Detallado) igual al formato
    que ya conocen de 'Control de Carnet de Sanidad.xlsx'.
    """
    tiendas_ids = get_tiendas_jurisdiccion(request.user)
    if not tiendas_ids:
        messages.warning(request, "No tienes tiendas bajo tu jurisdicción.")
        return redirect('panel_carnets')

    tiendas = Tienda.objects.filter(
        pk__in=tiendas_ids, estado=True
    ).prefetch_related('empleado_set', 'empleado_set__documento_carnet').order_by('codigoTienda')

    hoy = date.today()
    limite_por_vencer = hoy + timedelta(days=30)

    wb = openpyxl.Workbook()

    # ── HOJA 1: RESUMEN ──
    ws_resumen = wb.active
    ws_resumen.title = 'Resumen'

    ws_resumen.cell(row=1, column=2, value='Reporte Control Carnet de Sanidad - Resumen').font = _TITLE_FONT
    ws_resumen.cell(row=2, column=2, value=f'Última Actualización: {hoy.strftime("%d/%m/%Y")}').font = _SUBTITLE_FONT

    _apply_header_row(ws_resumen, 4, ['', 'Nombre de tienda', 'Total Planilla', 'Estado', '#', '%'])

    row = 5
    for tienda in tiendas:
        empleados = [e for e in tienda.empleado_set.all() if e.estado]
        total = len(empleados)
        if total == 0:
            continue

        stats = {'OK': 0, 'POR VENCER': 0, 'VENCIDO': 0, 'NO REGISTRADO': 0}
        for emp in empleados:
            carnet = getattr(emp, 'documento_carnet', None)
            if not carnet:
                stats['NO REGISTRADO'] += 1
            elif carnet.fechaVencimiento < hoy:
                stats['VENCIDO'] += 1
            elif carnet.fechaVencimiento <= limite_por_vencer:
                stats['POR VENCER'] += 1
            else:
                stats['OK'] += 1

        first_row = True
        for estado, count in stats.items():
            if count == 0:
                continue
            if first_row:
                _apply_data_cell(ws_resumen, row, 1, '')
                _apply_data_cell(ws_resumen, row, 2, tienda.codigoTienda)
                _apply_data_cell(ws_resumen, row, 3, total, center=True)
                first_row = False
            else:
                _apply_data_cell(ws_resumen, row, 1, '')
                _apply_data_cell(ws_resumen, row, 2, '')
                _apply_data_cell(ws_resumen, row, 3, '')

            estado_cell = _apply_data_cell(ws_resumen, row, 4, estado, center=True)
            _apply_data_cell(ws_resumen, row, 5, count, center=True)
            pct_cell = _apply_data_cell(ws_resumen, row, 6, count / total, center=True)
            pct_cell.number_format = '0.00%'

            fill_map = {'OK': _GREEN_FILL, 'POR VENCER': _YELLOW_FILL, 'VENCIDO': _RED_FILL, 'NO REGISTRADO': _RED_FILL}
            if estado in fill_map:
                estado_cell.fill = fill_map[estado]
                pct_cell.fill = fill_map[estado]

            row += 1

    _auto_column_widths(ws_resumen)

    # ── HOJA 2: DETALLADO ──
    ws_detalle = wb.create_sheet('Detallado')

    ws_detalle.cell(row=1, column=1, value='Reporte Control Carnet de Sanidad - Detallado').font = _TITLE_FONT
    ws_detalle.cell(row=2, column=1, value=f'Última Actualización: {hoy.strftime("%d/%m/%Y")}').font = _SUBTITLE_FONT

    headers_det = ['Tienda', 'Colaborador', 'DNI', 'Cargo', 'Carnet de Sanidad', 'Fecha Expiración', 'Estado']
    _apply_header_row(ws_detalle, 4, headers_det)

    row = 5
    for tienda in tiendas:
        empleados = [e for e in tienda.empleado_set.all() if e.estado]
        empleados.sort(key=lambda e: (
            0 if not hasattr(e, 'documento_carnet') else
            (1 if e.documento_carnet.fechaVencimiento < hoy else
             2 if e.documento_carnet.fechaVencimiento <= limite_por_vencer else 3),
            getattr(getattr(e, 'documento_carnet', None), 'fechaVencimiento', None) or date.max,
        ))

        for emp in empleados:
            carnet = getattr(emp, 'documento_carnet', None)

            if not carnet:
                estado = 'NO REGISTRADO'
                codigo = 'NO REGISTRADO'
                fecha_venc = None
            elif carnet.fechaVencimiento < hoy:
                estado = 'VENCIDO'
                codigo = carnet.codigo or ''
                fecha_venc = carnet.fechaVencimiento
            elif carnet.fechaVencimiento <= limite_por_vencer:
                estado = 'POR VENCER'
                codigo = carnet.codigo or ''
                fecha_venc = carnet.fechaVencimiento
            else:
                estado = 'OK'
                codigo = carnet.codigo or ''
                fecha_venc = carnet.fechaVencimiento

            _apply_data_cell(ws_detalle, row, 1, tienda.codigoTienda)
            _apply_data_cell(ws_detalle, row, 2, f"{emp.nombres} {emp.apellidosPater} {emp.apellidosMater}")
            _apply_data_cell(ws_detalle, row, 3, emp.dni or emp.carnetExtranjeria or '', center=True)
            _apply_data_cell(ws_detalle, row, 4, emp.cargo or '')

            _apply_data_cell(ws_detalle, row, 5, codigo, center=True)
            if fecha_venc:
                _apply_data_cell(ws_detalle, row, 6, fecha_venc.strftime('%d/%m/%Y'), center=True)
            else:
                _apply_data_cell(ws_detalle, row, 6, 'NO REGISTRADO', center=True)

            estado_cell = _apply_data_cell(ws_detalle, row, 7, estado, center=True)
            fill_map = {'OK': _GREEN_FILL, 'POR VENCER': _YELLOW_FILL, 'VENCIDO': _RED_FILL, 'NO REGISTRADO': _RED_FILL}
            if estado in fill_map:
                estado_cell.fill = fill_map[estado]

            row += 1

    ws_detalle.column_dimensions['A'].width = 22
    ws_detalle.column_dimensions['B'].width = 35
    ws_detalle.column_dimensions['C'].width = 12
    ws_detalle.column_dimensions['D'].width = 25
    ws_detalle.column_dimensions['E'].width = 20
    ws_detalle.column_dimensions['F'].width = 18
    ws_detalle.column_dimensions['G'].width = 16

    filename = f"Control_Carnets_Sanidad_{hoy.strftime('%Y%m%d')}.xlsx"
    return _build_response(wb, filename)


# ──────────────────────────────────────────────
# 4. EXPORTAR EMPLEADOS POR TIENDA
# ──────────────────────────────────────────────

@login_required(login_url='signin')
def exportar_empleados_excel(request):
    """Genera un Excel con los empleados de las tiendas del usuario."""
    tiendas_ids = get_tiendas_jurisdiccion(request.user)
    if not tiendas_ids:
        messages.warning(request, "No tienes tiendas bajo tu jurisdicción.")
        return redirect('home')

    tiendas = Tienda.objects.filter(
        pk__in=tiendas_ids, estado=True
    ).prefetch_related('empleado_set').order_by('codigoTienda')

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Empleados'

    ws.cell(row=1, column=1, value='Listado de Empleados').font = _TITLE_FONT
    ws.cell(row=2, column=1, value=f'Generado: {date.today().strftime("%d/%m/%Y")}').font = _SUBTITLE_FONT

    headers = ['Tienda', 'DNI', 'Nombres', 'Apellido Paterno', 'Apellido Materno', 'Cargo', 'Estado']
    _apply_header_row(ws, 4, headers)

    row = 5
    for tienda in tiendas:
        for emp in tienda.empleado_set.all().order_by('apellidosPater', 'nombres'):
            _apply_data_cell(ws, row, 1, tienda.codigoTienda)
            _apply_data_cell(ws, row, 2, emp.dni or emp.carnetExtranjeria or '', center=True)
            _apply_data_cell(ws, row, 3, emp.nombres)
            _apply_data_cell(ws, row, 4, emp.apellidosPater)
            _apply_data_cell(ws, row, 5, emp.apellidosMater)
            _apply_data_cell(ws, row, 6, emp.cargo or '')
            estado_cell = _apply_data_cell(ws, row, 7, 'Activo' if emp.estado else 'Inactivo', center=True)
            estado_cell.fill = _GREEN_FILL if emp.estado else _RED_FILL
            row += 1

    _auto_column_widths(ws)

    filename = f"Empleados_{date.today().strftime('%Y%m%d')}.xlsx"
    return _build_response(wb, filename)
