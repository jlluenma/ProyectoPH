import logging
import re
import base64
from io import BytesIO
from datetime import datetime, date

from django.shortcuts import redirect, render
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.forms import ValidationError

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions, generics, throttling
from rest_framework.parsers import MultiPartParser, FormParser

from PIL import Image, ImageOps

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
        try:
            return super().update(request, *args, **kwargs)
        except Exception as e:
            logger.error(f"Error actualizando carnet {kwargs.get('pk')}: {type(e).__name__}: {e}", exc_info=True)
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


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
        except Usuario.DoesNotExist:
            return Response({"error": "Perfil no encontrado."}, status=status.HTTP_403_FORBIDDEN)

        if not usuario.tiene_permiso('carnet_importar'):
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


class ScanCarnetThrottle(throttling.UserRateThrottle):
    rate = '10/min'


class CarnetScanPhotoAPIView(APIView):
    """
    POST /api/carnets/scan-photo/
    Recibe una foto de un carnet de sanidad y extrae datos via OCR (Tesseract).
    Retorna DNI, código, fechas para que el frontend pre-llene el formulario.
    """
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ScanCarnetThrottle]
    parser_classes = (MultiPartParser, FormParser)

    MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
    ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png', 'webp'}
    MAGIC_BYTES = {
        b'\xff\xd8\xff': 'image/jpeg',
        b'\x89PNG': 'image/png',
        b'RIFF': 'image/webp',
    }

    # Regex para extraer datos del carnet
    RE_DNI = re.compile(r'\b(\d{8})\b')
    RE_CODIGO = re.compile(r'CARNET\s*N[°o]?\s*:?\s*(.+)', re.IGNORECASE)
    RE_FECHA_ISO = re.compile(r'(\d{4}[-/]\d{2}[-/]\d{2})')
    RE_FECHA_DMY = re.compile(r'(\d{2}[-/]\d{2}[-/]\d{4})')
    RE_FECHA_EMI = re.compile(r'(?:Fecha\s*Emi[.:\s]|Fec\.?\s*Reg[.:\s])\s*(\d{4}[-/]\d{2}[-/]\d{2}|\d{2}[-/]\d{2}[-/]\d{4})', re.IGNORECASE)
    RE_FECHA_VENC = re.compile(r'(?:Fecha\s*Venc[.:\s]|Fec\.?\s*Venc[.:\s])\s*(\d{4}[-/]\d{2}[-/]\d{2}|\d{2}[-/]\d{2}[-/]\d{4})', re.IGNORECASE)
    RE_VIGENCIA = re.compile(r'(?:VIGENCIA|VIG\.?)\s*:?\s*(\d+)\s*MESES?', re.IGNORECASE)

    def _validate_image(self, archivo):
        if archivo.size > self.MAX_FILE_SIZE:
            return "La imagen excede el límite de 10 MB."

        ext = archivo.name.rsplit('.', 1)[-1].lower() if '.' in archivo.name else ''
        if ext not in self.ALLOWED_EXTENSIONS:
            return f"Formato no soportado (.{ext}). Usa JPG, PNG o WebP."

        header = archivo.read(8)
        archivo.seek(0)
        valid = any(header[:len(magic)] == magic for magic in self.MAGIC_BYTES)
        if not valid:
            return "El archivo no es una imagen válida."
        return None

    def _parse_fecha(self, fecha_str):
        """Intenta parsear una fecha en varios formatos."""
        fecha_str = fecha_str.replace('/', '-').strip()
        for fmt in ('%Y-%m-%d', '%d-%m-%Y'):
            try:
                return datetime.strptime(fecha_str, fmt).strftime('%Y-%m-%d')
            except ValueError:
                continue
        return None

    def _extract_data(self, text):
        """Extrae datos estructurados del texto OCR."""
        datos = {
            'dni': None,
            'codigo': None,
            'fecha_emision': None,
            'fecha_vencimiento': None,
            'vigencia_meses': None,
            'confianza': 'baja',
        }

        # DNI — buscar todos los números de 8 dígitos, tomar el primero
        dnis = self.RE_DNI.findall(text)
        if dnis:
            datos['dni'] = dnis[0]

        # Código del carnet
        m_codigo = self.RE_CODIGO.search(text)
        if m_codigo:
            codigo = m_codigo.group(1).strip()
            # Limpiar caracteres basura del OCR
            codigo = re.sub(r'[^\w\-./]', '', codigo)
            if len(codigo) >= 3:
                datos['codigo'] = codigo

        # Fecha de emisión (buscar label específico primero)
        m_emi = self.RE_FECHA_EMI.search(text)
        if m_emi:
            datos['fecha_emision'] = self._parse_fecha(m_emi.group(1))

        # Fecha de vencimiento (buscar label específico primero)
        m_venc = self.RE_FECHA_VENC.search(text)
        if m_venc:
            datos['fecha_vencimiento'] = self._parse_fecha(m_venc.group(1))

        # Vigencia en meses
        m_vig = self.RE_VIGENCIA.search(text)
        if m_vig:
            datos['vigencia_meses'] = int(m_vig.group(1))

        # Si no hay fecha de vencimiento explícita pero hay emisión + vigencia, calcular
        if not datos['fecha_vencimiento'] and datos['fecha_emision'] and datos['vigencia_meses']:
            try:
                from dateutil.relativedelta import relativedelta
                fecha_em = datetime.strptime(datos['fecha_emision'], '%Y-%m-%d')
                fecha_venc = fecha_em + relativedelta(months=datos['vigencia_meses'])
                datos['fecha_vencimiento'] = fecha_venc.strftime('%Y-%m-%d')
            except ImportError:
                logger.error("python-dateutil no instalado — no se puede calcular fecha de vencimiento")
            except ValueError as e:
                logger.warning(f"Error calculando fecha vencimiento: {e}")

        # Si no se encontraron fechas con labels, buscar fechas sueltas
        if not datos['fecha_emision'] and not datos['fecha_vencimiento']:
            fechas_iso = self.RE_FECHA_ISO.findall(text)
            fechas_dmy = self.RE_FECHA_DMY.findall(text)
            todas_fechas = []
            for f in fechas_iso:
                parsed = self._parse_fecha(f)
                if parsed:
                    todas_fechas.append(parsed)
            for f in fechas_dmy:
                parsed = self._parse_fecha(f)
                if parsed:
                    todas_fechas.append(parsed)
            # Deduplicar y ordenar
            todas_fechas = sorted(set(todas_fechas))
            if len(todas_fechas) >= 2:
                datos['fecha_emision'] = todas_fechas[0]
                datos['fecha_vencimiento'] = todas_fechas[-1]
            elif len(todas_fechas) == 1:
                datos['fecha_vencimiento'] = todas_fechas[0]

        # Calcular confianza
        campos_encontrados = sum(1 for k in ('dni', 'fecha_vencimiento', 'codigo') if datos[k])
        if campos_encontrados >= 3:
            datos['confianza'] = 'alta'
        elif campos_encontrados >= 2:
            datos['confianza'] = 'media'

        return datos

    def post(self, request):
        try:
            usuario = Usuario.objects.select_related('idRolFK').get(user=request.user)
        except Usuario.DoesNotExist:
            return Response({"error": "Perfil no encontrado."}, status=status.HTTP_403_FORBIDDEN)

        if not usuario.tiene_permiso('carnet_escanear'):
            return Response({"error": "No tienes permisos para escanear carnets."}, status=status.HTTP_403_FORBIDDEN)

        archivo = request.FILES.get('foto')
        if not archivo:
            return Response({"error": "No se envió ninguna imagen."}, status=status.HTTP_400_BAD_REQUEST)

        error_validacion = self._validate_image(archivo)
        if error_validacion:
            return Response({"error": error_validacion}, status=status.HTTP_400_BAD_REQUEST)

        # Procesar imagen para mejorar OCR
        try:
            img = Image.open(archivo)
            img = ImageOps.exif_transpose(img)

            # Limitar dimensiones para evitar decompression bombs
            MAX_DIMENSION = 4000
            if img.width > MAX_DIMENSION or img.height > MAX_DIMENSION:
                img.thumbnail((MAX_DIMENSION, MAX_DIMENSION), Image.LANCZOS)

            # Convertir a escala de grises para mejor OCR
            img = img.convert('L')

            # Redimensionar si es muy pequeña (OCR funciona mejor con imágenes grandes)
            if max(img.size) < 1000:
                factor = 1000 / max(img.size)
                img = img.resize((int(img.width * factor), int(img.height * factor)), Image.LANCZOS)

        except Exception:
            return Response(
                {"error": "No se pudo procesar la imagen."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Ejecutar OCR
        try:
            import pytesseract
            from django.conf import settings as django_settings
            tesseract_cmd = getattr(django_settings, 'TESSERACT_CMD', None)
            if tesseract_cmd:
                pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
            text = pytesseract.image_to_string(img, lang='spa', config='--psm 6')
        except Exception as e:
            logger.error(f"Error en OCR de carnet: {e}")
            return Response(
                {"error": "Error al procesar la imagen con OCR. Verifica que la foto sea legible."},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY
            )

        if not text or len(text.strip()) < 10:
            return Response({
                "datos_extraidos": {
                    "dni": None, "codigo": None,
                    "fecha_emision": None, "fecha_vencimiento": None,
                    "vigencia_meses": None, "confianza": "baja",
                },
                "empleado": None,
                "carnet_existente": None,
            }, status=status.HTTP_200_OK)

        # Extraer datos estructurados
        datos_extraidos = self._extract_data(text)

        # Buscar empleado por DNI en la jurisdicción del usuario
        empleado_info = None
        carnet_existente_info = None
        dni = datos_extraidos.get('dni')

        if dni:
            tiendas_permitidas = get_tiendas_jurisdiccion(request.user)
            try:
                empleado = Empleado.objects.select_related(
                    'idTiendaFK', 'documento_carnet'
                ).get(dni=dni, idTiendaFK_id__in=tiendas_permitidas, estado=True)

                empleado_info = {
                    "id": empleado.idEmpleadoPK,
                    "nombre": f"{empleado.nombres} {empleado.apellidosPater} {empleado.apellidosMater or ''}".strip(),
                    "dni": empleado.dni,
                    "tienda_codigo": empleado.idTiendaFK.codigoTienda if empleado.idTiendaFK else None,
                }

                carnet = getattr(empleado, 'documento_carnet', None)
                if carnet:
                    carnet_existente_info = {
                        "id": carnet.idCarnetPK,
                        "codigo": carnet.codigo,
                        "fecha_vencimiento": carnet.fechaVencimiento.strftime('%Y-%m-%d') if carnet.fechaVencimiento else None,
                        "vigente": carnet.es_vigente,
                    }

            except Empleado.DoesNotExist:
                pass
            except Empleado.MultipleObjectsReturned:
                empleado_info = {"error": "Se encontró más de un empleado con ese DNI."}

        return Response({
            "datos_extraidos": datos_extraidos,
            "empleado": empleado_info,
            "carnet_existente": carnet_existente_info,
        }, status=status.HTTP_200_OK)
