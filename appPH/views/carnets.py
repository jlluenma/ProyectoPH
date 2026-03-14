import logging
from datetime import datetime, date

from django.shortcuts import redirect, render
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.forms import ValidationError

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions, generics
from rest_framework.parsers import MultiPartParser, FormParser

from ..models import Usuario, Tienda, Empleado, Carnet
from ..serializers import CarnetSerializer
from .helpers import get_tiendas_jurisdiccion

logger = logging.getLogger('appPH')


@login_required(login_url='signin')
def panelCarnets(request):

    tiendas_ids_jurisdiccion = set()

    try:
        usuario = Usuario.objects.select_related('idRolFK', 'idEmpleadoFK__idTiendaFK').get(user=request.user)
        rol_lower = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else None

        if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK:
            tiendas_ids_jurisdiccion.add(usuario.idEmpleadoFK.idTiendaFK.idTiendaPK)

        if rol_lower in ["gerente de área", "gerente regional"]:
            subordinate_stores_ids = Tienda.objects.filter(
                idGerenteFK__idJefeFK=usuario
            ).values_list('idTiendaPK', flat=True)
            tiendas_ids_jurisdiccion.update(subordinate_stores_ids)

        elif rol_lower == "administrador":
            tiendas_ids_jurisdiccion.update(
                Tienda.objects.values_list('idTiendaPK', flat=True)
            )

    except Usuario.DoesNotExist:
        messages.error(request, "Tu perfil de usuario no existe.")
        return redirect('signin')

    except AttributeError:
        messages.error(request, "Tu perfil no está asociado correctamente a una tienda para gestionar carnets.")
        return redirect('home')

    tiendas_ids_list = list(tiendas_ids_jurisdiccion)
    if not tiendas_ids_list:
        messages.warning(request, "No hay tiendas bajo tu jurisdicción para gestionar carnets.")
        return redirect('home')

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

    # --- AGRUPAMIENTO DE DATOS POR TIENDA ---
    tiendas_por_jurisdiccion = {}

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

    for carnet in carnets_vigentes:
        store_id = carnet.idEmpleadoFK.idTiendaFK_id
        if store_id in tiendas_por_jurisdiccion:
            tiendas_por_jurisdiccion[store_id]['carnets_vigentes'].append(carnet)

    for empleado in empleados_faltantes:
        store_id = empleado.idTiendaFK.idTiendaPK
        if store_id in tiendas_por_jurisdiccion:
            tiendas_por_jurisdiccion[store_id]['empleados_faltantes'].append(empleado)
            tiendas_por_jurisdiccion[store_id]['total_faltantes'] += 1

    reporte_final_list = list(tiendas_por_jurisdiccion.values())

    return render(request, 'html/panel-carnets.html', {
        'tiendas_ids': tiendas_ids_list,
        'reporte_tiendas': reporte_final_list,
    })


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
    """
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = (MultiPartParser, FormParser)

    MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB
    MAX_ROWS = 1000

    def post(self, request):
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
                if total_uncompressed > 50 * 1024 * 1024:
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

        tiendas_permitidas = get_tiendas_jurisdiccion(request.user)
        if not tiendas_permitidas:
            wb.close()
            return Response({"error": "No tienes tiendas bajo tu jurisdicción."}, status=status.HTTP_403_FORBIDDEN)

        empleados_jurisdiccion = Empleado.objects.filter(
            idTiendaFK_id__in=tiendas_permitidas, estado=True
        ).select_related('documento_carnet')
        empleados_por_dni = {emp.dni: emp for emp in empleados_jurisdiccion if emp.dni}

        creados = []
        omitidos = []
        errores = []
        hoy = date.today()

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

                empleado = empleados_por_dni.get(dni)
                if not empleado:
                    errores.append({"fila": i, "dni": dni, "razon": "DNI no encontrado en empleados de tu jurisdicción"})
                    continue

                carnet_existente = getattr(empleado, 'documento_carnet', None)
                codigo = str(codigo_raw).strip() if codigo_raw and str(codigo_raw).strip() not in ('NO REGISTRADO', '-', '') else None

                if carnet_existente:
                    misma_fecha = carnet_existente.fechaVencimiento == fecha_vencimiento
                    mismo_codigo = (carnet_existente.codigo or '') == (codigo or '')
                    if misma_fecha and mismo_codigo:
                        omitidos.append({
                            "dni": dni,
                            "nombre": f"{empleado.nombres} {empleado.apellidosPater}",
                            "razon": f"Ya tiene carnet con mismos datos (vence {carnet_existente.fechaVencimiento.strftime('%d/%m/%Y')})"
                        })
                        continue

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
