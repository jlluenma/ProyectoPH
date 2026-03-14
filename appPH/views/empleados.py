import json
import re
import logging

from django.shortcuts import redirect, render, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.utils.decorators import method_decorator
from django.contrib import messages
from django.db import transaction
from django.forms import ValidationError
from django.http import JsonResponse
from django.views.generic import View
from django.contrib.auth.models import User

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from rest_framework.parsers import MultiPartParser, FormParser

from ..models import Usuario, Tienda, Empleado, Rol
from .helpers import get_tiendas_jurisdiccion

logger = logging.getLogger('appPH')


@method_decorator(login_required(login_url='signin'), name='dispatch')
class GestionEmpleadosView(View):
    def get(self, request, tienda_id):
        tienda = get_object_or_404(Tienda, pk=tienda_id)

        try:
            usuario = Usuario.objects.get(user=request.user)
            rol_lower = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else ""
            tiene_acceso = False

            if "administrador" in rol_lower:
                tiene_acceso = True
            elif tienda.idGerenteFK == usuario:
                tiene_acceso = True
            elif tienda.idGerenteFK and tienda.idGerenteFK.idJefeFK == usuario:
                tiene_acceso = True
            elif tienda.idGerenteFK is None and rol_lower in ["gerente de área", "gerente regional"]:
                tiene_acceso = Usuario.objects.filter(
                    idJefeFK=usuario, idEmpleadoFK__idTiendaFK=tienda
                ).exists()

            if not tiene_acceso:
                if usuario.idEmpleadoFK and usuario.idEmpleadoFK.idTiendaFK == tienda:
                    tiene_acceso = True

            if not tiene_acceso:
                messages.error(request, "No tienes permiso para gestionar esta tienda.")
                return redirect('gestion_tiendas')

        except Usuario.DoesNotExist:
            return redirect('home')

        empleados = tienda.empleado_set.all().order_by('nombres')
        return render(request, 'html/gestion_empleados.html', {
            'tienda': tienda,
            'empleados': empleados
        })


@method_decorator(login_required(login_url='signin'), name='dispatch')
class EmpleadoAPIView(View):
    def post(self, request):
        try:
            data = json.loads(request.body)
            pk = data.get('idEmpleadoPK')
            tienda_id = data.get('idTiendaFK')

            tiendas = get_tiendas_jurisdiccion(request.user)

            if pk:
                empleado = get_object_or_404(Empleado, pk=pk)
                if empleado.idTiendaFK_id not in tiendas:
                    return JsonResponse({'error': 'Sin permiso sobre este empleado.'}, status=403)
            else:
                if tienda_id and int(tienda_id) not in tiendas:
                    return JsonResponse({'error': 'Sin permiso sobre esta tienda.'}, status=403)
                empleado = Empleado()
                empleado.idTiendaFK = get_object_or_404(Tienda, pk=tienda_id)

            empleado.nombres = data.get('nombres', '').upper()
            empleado.apellidosPater = data.get('apellidosPater', '').upper()
            empleado.apellidosMater = data.get('apellidosMater', '').upper()
            empleado.dni = data.get('dni')
            empleado.cargo = data.get('cargo')
            empleado.estado = data.get('estado', True)

            try:
                empleado.full_clean()
                empleado.save()

                # --- AUTO-PROMOCIÓN A USUARIO (Gerente de Tienda o Asistente Gerencial) ---
                cargo_lower = empleado.cargo.lower() if empleado.cargo else ""
                es_gerente = "gerente de tienda" in cargo_lower
                es_asistente = "asistente gerencial" in cargo_lower

                if (es_gerente or es_asistente) and empleado.estado:
                    user_obj = None
                    if User.objects.filter(username=empleado.dni).exists():
                        user_obj = User.objects.get(username=empleado.dni)
                    else:
                        user_obj = User.objects.create_user(username=empleado.dni, password=empleado.dni)

                    rol_nombre = "Gerente de Tienda" if es_gerente else "Asistente Gerencial"
                    rol_obj, _ = Rol.objects.get_or_create(
                        nombreRol__iexact=rol_nombre,
                        defaults={'nombreRol': rol_nombre, 'descripcion': 'Rol generado automáticamente', 'estado': True}
                    )

                    jefe_directo = None
                    tienda_obj = empleado.idTiendaFK

                    if es_gerente:
                        try:
                            jefe_directo = Usuario.objects.get(user=request.user)
                        except Usuario.DoesNotExist: pass
                    elif es_asistente:
                        if tienda_obj and tienda_obj.idGerenteFK:
                            jefe_directo = tienda_obj.idGerenteFK
                        else:
                            try:
                                jefe_directo = Usuario.objects.get(user=request.user)
                            except Usuario.DoesNotExist: pass

                    try:
                        perfil = Usuario.objects.get(user=user_obj)
                        perfil.idRolFK = rol_obj
                        perfil.idJefeFK = jefe_directo
                        if not perfil.idEmpleadoFK:
                            perfil.idEmpleadoFK = empleado
                        elif perfil.idEmpleadoFK != empleado:
                            perfil.idEmpleadoFK = empleado
                        perfil.save()
                    except Usuario.DoesNotExist:
                        try:
                            perfil = Usuario.objects.get(nombreUsuario=empleado.dni)
                            perfil.user = user_obj
                            perfil.idRolFK = rol_obj
                            perfil.idJefeFK = jefe_directo
                            if not perfil.idEmpleadoFK:
                                perfil.idEmpleadoFK = empleado
                            perfil.save()
                        except Usuario.DoesNotExist:
                            perfil = Usuario.objects.create(
                                user=user_obj,
                                idRolFK=rol_obj,
                                idJefeFK=jefe_directo,
                                idEmpleadoFK=empleado,
                                nombreUsuario=empleado.dni,
                                estado=True
                            )

                    if es_gerente:
                         tienda_obj = empleado.idTiendaFK
                         if tienda_obj and (tienda_obj.idGerenteFK is None or tienda_obj.idGerenteFK.idEmpleadoFK == empleado):
                            empleado.refresh_from_db()
                            if hasattr(empleado, 'usuario_sistema'):
                                tienda_obj.idGerenteFK = empleado.usuario_sistema
                                tienda_obj.save()

                return JsonResponse({'success': True, 'id': empleado.idEmpleadoPK})
            except ValidationError as e:
                 logger.warning(f"Error validación promoción gerente: {e}")
                 return JsonResponse({'error': 'Error de validación al promocionar gerente.'}, status=400)
            except Exception as e:
                 logger.error(f"Error al promocionar gerente: {e}")
                 return JsonResponse({'error': 'Error interno del servidor.'}, status=500)

        except Exception as e:
            logger.error(f"Error en gestión de empleados: {e}")
            return JsonResponse({'error': 'Error interno del servidor.'}, status=500)


class EmpleadoImportExcelAPIView(APIView):
    """
    POST /api/empleados/import-excel/
    Importa empleados desde un archivo Excel (.xlsx) para una tienda específica.
    """
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = (MultiPartParser, FormParser)

    MAX_FILE_SIZE = 5 * 1024 * 1024
    MAX_ROWS = 1000

    CARGO_MAP = {
        'asistente de tienda': 'Asistente gerencial',
        'asistente': 'Asistente gerencial',
        'entrenador ph': 'Entrenador',
        'entrenador': 'Entrenador',
        'gerente de tienda': 'Gerente de tienda',
    }

    def _map_cargo(self, cargo_irest, cargo_micros):
        """Mapea cargo del Excel al cargo del sistema."""
        for raw in [cargo_irest, cargo_micros]:
            if not raw:
                continue
            raw_lower = raw.strip().lower()
            if raw_lower in self.CARGO_MAP:
                return self.CARGO_MAP[raw_lower]
            for key, val in self.CARGO_MAP.items():
                if key in raw_lower:
                    return val
            if 'part time' in raw_lower or 'part-time' in raw_lower:
                return 'Part-time'
            if 'full time' in raw_lower or 'full-time' in raw_lower:
                return 'Full-time'
        return 'Part-time'

    def _consultar_reniec(self, dni):
        """Consulta la API de RENIEC para obtener nombres por DNI."""
        import json as json_mod
        import urllib.request
        from decouple import config as env_config

        token = env_config('APIPERU_TOKEN', default='')
        if not token:
            return None

        try:
            url = "https://apiperu.dev/api/dni"
            payload = json_mod.dumps({'dni': dni}).encode('utf-8')
            req = urllib.request.Request(url, data=payload, headers={
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {token}'
            })
            with urllib.request.urlopen(req, timeout=10) as response:
                res_data = json_mod.loads(response.read().decode('utf-8'))
                if res_data.get('success') and res_data.get('data'):
                    data = res_data['data']
                    return {
                        'nombres': data.get('nombres', ''),
                        'apellido_paterno': data.get('apellido_paterno', ''),
                        'apellido_materno': data.get('apellido_materno', ''),
                    }
        except Exception as e:
            logger.warning(f"RENIEC lookup falló para DNI {dni}: {e}")
        return None

    def _parsear_nombre_excel(self, nombre_completo):
        """Parsea 'NOMBRES APELLIDO1 APELLIDO2' del Excel como fallback."""
        partes = nombre_completo.strip().split() if nombre_completo else []
        if len(partes) >= 3:
            return {
                'nombres': ' '.join(partes[:-2]),
                'apellido_paterno': partes[-2],
                'apellido_materno': partes[-1],
            }
        elif len(partes) == 2:
            return {'nombres': partes[0], 'apellido_paterno': partes[1], 'apellido_materno': ''}
        elif len(partes) == 1:
            return {'nombres': partes[0], 'apellido_paterno': '', 'apellido_materno': ''}
        return None

    def post(self, request):
        try:
            usuario = Usuario.objects.select_related('idRolFK').get(user=request.user)
            rol = usuario.idRolFK.nombreRol.lower() if usuario.idRolFK else ""
        except Usuario.DoesNotExist:
            return Response({"error": "Perfil no encontrado."}, status=status.HTTP_403_FORBIDDEN)

        from appPH.constantes import ROLES_GERENCIALES
        if rol not in ROLES_GERENCIALES:
            return Response({"error": "No tienes permisos para importar empleados."}, status=status.HTTP_403_FORBIDDEN)

        tienda_id = request.data.get('tienda_id')
        if not tienda_id:
            return Response({"error": "No se especificó la tienda."}, status=status.HTTP_400_BAD_REQUEST)

        tiendas_permitidas = get_tiendas_jurisdiccion(request.user)
        try:
            tienda_id = int(tienda_id)
        except (ValueError, TypeError):
            return Response({"error": "ID de tienda inválido."}, status=status.HTTP_400_BAD_REQUEST)

        if tienda_id not in tiendas_permitidas:
            return Response({"error": "Sin permiso sobre esta tienda."}, status=status.HTTP_403_FORBIDDEN)

        tienda = get_object_or_404(Tienda, pk=tienda_id)

        archivo = request.FILES.get('archivo')
        if not archivo:
            return Response({"error": "No se envió ningún archivo."}, status=status.HTTP_400_BAD_REQUEST)

        if archivo.size > self.MAX_FILE_SIZE:
            return Response({"error": "El archivo excede el límite de 5 MB."}, status=status.HTTP_400_BAD_REQUEST)

        header = archivo.read(4)
        archivo.seek(0)
        if header[:4] != b'PK\x03\x04':
            return Response({"error": "El archivo no es un Excel válido (.xlsx)."}, status=status.HTTP_400_BAD_REQUEST)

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
            return Response({"error": "No se pudo leer el archivo Excel."}, status=status.HTTP_400_BAD_REQUEST)

        ws = wb['Detallado'] if 'Detallado' in wb.sheetnames else wb.active

        col_map = {}
        header_row = None
        for row_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=10, values_only=False), start=1):
            for cell in row:
                val = str(cell.value or '').strip().upper()
                if val == 'DNI':
                    col_map['dni'] = cell.column - 1
                elif val == 'TIENDA' or (val == 'TIENDA' in val):
                    col_map['tienda'] = cell.column - 1
                elif 'COLABORADOR' in val or val == 'NOMBRE':
                    col_map['nombre'] = cell.column - 1
                elif 'CARGO MICROS' in val:
                    col_map['cargo_micros'] = cell.column - 1
                elif 'CARGO IREST' in val or 'CARGO' in val:
                    col_map['cargo_irest'] = cell.column - 1
            if 'dni' in col_map:
                header_row = row_idx
                break

        if 'dni' not in col_map:
            wb.close()
            return Response({"error": "No se encontró la columna DNI en el archivo."}, status=status.HTTP_400_BAD_REQUEST)

        rows = []
        for idx, row_data in enumerate(ws.iter_rows(min_row=header_row + 1, values_only=True)):
            if idx >= self.MAX_ROWS:
                break
            rows.append(row_data)
        wb.close()

        dnis_existentes = set(
            Empleado.objects.filter(idTiendaFK=tienda).values_list('dni', flat=True)
        )

        match_tienda = re.search(r'(\d+)', str(tienda.codigoTienda))
        codigo_tienda_num = match_tienda.group(1).lstrip('0') if match_tienda else str(tienda.codigoTienda)

        creados = []
        omitidos = []
        errores = []

        with transaction.atomic():
            for i, row_data in enumerate(rows, start=header_row + 1):
                if 'tienda' in col_map and col_map['tienda'] < len(row_data):
                    tienda_cell = str(row_data[col_map['tienda']] or '')
                    match_excel = re.search(r'(\d+)', tienda_cell)
                    codigo_excel_num = match_excel.group(1).lstrip('0') if match_excel else ''
                    if codigo_excel_num != codigo_tienda_num:
                        continue

                dni_raw = row_data[col_map['dni']] if col_map['dni'] < len(row_data) else None
                if not dni_raw:
                    continue
                dni = str(dni_raw).strip()
                if not re.match(r'^\d{8}$', dni):
                    errores.append({"fila": i, "dni": dni, "razon": "DNI inválido (debe ser 8 dígitos)"})
                    continue

                if dni in dnis_existentes:
                    nombre_col = col_map.get('nombre')
                    nombre_excel = str(row_data[nombre_col]).strip() if nombre_col is not None and nombre_col < len(row_data) and row_data[nombre_col] else dni
                    omitidos.append({"dni": dni, "nombre": nombre_excel, "razon": "Ya existe en esta tienda"})
                    continue

                reniec = self._consultar_reniec(dni)

                nombre_col = col_map.get('nombre')
                nombre_excel = str(row_data[nombre_col]).strip() if nombre_col is not None and nombre_col < len(row_data) and row_data[nombre_col] else None

                if reniec:
                    nombres = reniec['nombres'].upper()
                    ap_paterno = reniec['apellido_paterno'].upper()
                    ap_materno = reniec['apellido_materno'].upper()
                    fuente = 'RENIEC'
                elif nombre_excel:
                    parsed = self._parsear_nombre_excel(nombre_excel)
                    if parsed:
                        nombres = parsed['nombres'].upper()
                        ap_paterno = parsed['apellido_paterno'].upper()
                        ap_materno = parsed['apellido_materno'].upper()
                        fuente = 'Excel'
                    else:
                        errores.append({"fila": i, "dni": dni, "razon": "No se pudo obtener nombre (RENIEC falló y Excel vacío)"})
                        continue
                else:
                    errores.append({"fila": i, "dni": dni, "razon": "No se pudo obtener nombre (RENIEC falló y Excel vacío)"})
                    continue

                cargo_irest_col = col_map.get('cargo_irest')
                cargo_micros_col = col_map.get('cargo_micros')
                cargo_irest = str(row_data[cargo_irest_col]).strip() if cargo_irest_col is not None and cargo_irest_col < len(row_data) and row_data[cargo_irest_col] else None
                cargo_micros = str(row_data[cargo_micros_col]).strip() if cargo_micros_col is not None and cargo_micros_col < len(row_data) and row_data[cargo_micros_col] else None
                cargo = self._map_cargo(cargo_irest, cargo_micros)

                try:
                    emp = Empleado(
                        idTiendaFK=tienda,
                        nombres=nombres,
                        apellidosPater=ap_paterno,
                        apellidosMater=ap_materno,
                        dni=dni,
                        cargo=cargo,
                        estado=True
                    )
                    Empleado.objects.bulk_create([emp])
                    dnis_existentes.add(dni)

                    creados.append({
                        "dni": dni,
                        "nombre": f"{nombres} {ap_paterno} {ap_materno}",
                        "cargo": cargo,
                        "fuente": fuente
                    })
                except Exception as e:
                    logger.error(f"Error creando empleado DNI {dni}: {e}")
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


@method_decorator(login_required(login_url='signin'), name='dispatch')
class ConsultaDNIView(View):
    def post(self, request):
        import urllib.request

        try:
            data = json.loads(request.body)
            dni = data.get('dni')
            if not dni or len(dni) != 8:
                return JsonResponse({'success': False, 'message': 'DNI inválido'})

            from decouple import config as env_config
            token = env_config('APIPERU_TOKEN', default='')
            if not token:
                return JsonResponse({'success': False, 'message': 'Token de API no configurado'}, status=500)
            url = "https://apiperu.dev/api/dni"
            payload = json.dumps({'dni': dni}).encode('utf-8')

            req = urllib.request.Request(url, data=payload, headers={
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {token}'
            })

            with urllib.request.urlopen(req) as response:
                res_data = json.loads(response.read().decode('utf-8'))
                return JsonResponse(res_data)

        except Exception as e:
            logger.error(f"Error consultando DNI: {e}")
            return JsonResponse({'success': False, 'message': 'Error al consultar el DNI.'}, status=500)
