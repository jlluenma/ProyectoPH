import os
from datetime import datetime
# IMPORTA LOS MODELOS NECESARIOS AQUÍ:
from .models import Tienda, Marca
from PIL import Image,ImageOps, UnidentifiedImageError
from io import BytesIO
from django.core.files.uploadedfile import InMemoryUploadedFile
import sys 

def get_tienda_path_components(tienda_instance):
    """ Genera los componentes base de la ruta: MARCA/CODIGO_TIENDA """
    if not tienda_instance or not hasattr(tienda_instance, 'idMarcaFK') or not tienda_instance.idMarcaFK:
        return 'NO_ASIGNADA', 'TIENDA_DESCONOCIDA'
        
    marca_nombre = tienda_instance.idMarcaFK.nombreMarca.upper().strip().replace(' ', '_')
    codigo_tienda = tienda_instance.codigoTienda.upper().strip().replace(' ', '')
    
    return marca_nombre, codigo_tienda

def evidencia_upload_path(instance, filename):
    """ 
    Ruta para Cloudinary: MARCA/CODIGO/evidencias/AAAA/MM/archivo.webp 
    """
    try:
        # Navegación FK: Evidencia -> Detalle -> Auditoria -> Tienda
        detalle = getattr(instance, 'idDetalleFK', None)
        auditoria = getattr(detalle, 'idAuditoriaFK', None)
        tienda = getattr(auditoria, 'idTiendaFK', None)
        
        marca_nombre, codigo_tienda = get_tienda_path_components(tienda)
        
        # 💡 CORRECCIÓN: Usamos idDetallePK en lugar de .id
        detalle_id = detalle.idDetallePK if detalle else 'temp'
        
    except Exception:
        marca_nombre = "SIN_MARCA"
        codigo_tienda = "ERROR_RUTA"
        detalle_id = "temp"
    
    ahora = datetime.now()
    ext = filename.split('.')[-1]
    
    # Nombre del archivo con ID del detalle para evitar colisiones
    nuevo_nombre = f"{detalle_id}_{ahora.strftime('%d%H%M')}.{ext}"
    
    return f"{marca_nombre}/{codigo_tienda}/evidencias/{ahora.year}/{ahora.month:02d}/{nuevo_nombre}"

def checklist_evidencia_upload_path(instance, filename):
    """
    Ruta para Cloudinary: MARCA/CODIGO/checklist_evidencias/AAAA/MM/archivo.webp
    Navegacion FK: EvidenciaChecklist -> ChecklistRespuesta -> DetalleAuditoria -> Auditoria -> Tienda
    """
    try:
        respuesta = getattr(instance, 'idChecklistRespuestaFK', None)
        detalle = getattr(respuesta, 'idDetalleFK', None)
        auditoria = getattr(detalle, 'idAuditoriaFK', None)
        tienda = getattr(auditoria, 'idTiendaFK', None)

        marca_nombre, codigo_tienda = get_tienda_path_components(tienda)

        respuesta_id = respuesta.idChecklistRespuestaPK if respuesta else 'temp'
    except Exception:
        marca_nombre = "SIN_MARCA"
        codigo_tienda = "ERROR_RUTA"
        respuesta_id = "temp"

    ahora = datetime.now()
    ext = filename.split('.')[-1]
    nuevo_nombre = f"chk{respuesta_id}_{ahora.strftime('%d%H%M')}.{ext}"

    return f"{marca_nombre}/{codigo_tienda}/checklist_evidencias/{ahora.year}/{ahora.month:02d}/{nuevo_nombre}"

def carnet_upload_path(instance, filename):
    """ 
    Ruta para Cloudinary: MARCA/CODIGO/carnets/AAAA/MM/archivo.webp 
    """
    try:
        empleado = getattr(instance, 'idEmpleadoFK', None)
        tienda = getattr(empleado, 'idTiendaFK', None)
        
        marca_nombre, codigo_tienda = get_tienda_path_components(tienda)
    except Exception:
        marca_nombre = "SIN_MARCA"
        codigo_tienda = "ERROR_RUTA"
    
    ahora = datetime.now()
    
    return f"{marca_nombre}/{codigo_tienda}/carnets/{ahora.year}/{ahora.month:02d}/{filename}"


# --- FUNCIÓN DE COMPRESIÓN ---

def comprimir_imagen_webp(uploaded_image):
    print(f"--- [DEBUG] Procesando imagen: {uploaded_image.name} ---")

    filename = uploaded_image.name
    if not filename.lower().endswith(('.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.webp')):
        return uploaded_image

    try:
        if hasattr(uploaded_image, 'seek'):
            uploaded_image.seek(0)

        with Image.open(uploaded_image) as img_original:
            img_original.load()
            img = img_original.copy()

            img = ImageOps.exif_transpose(img)
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")

            max_dimension = 1000 
            if img.width > max_dimension or img.height > max_dimension:
                img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)

            output_io = BytesIO()
            img.save(output_io, format='WEBP', quality=75, method=6)
            output_io.seek(0)

            # 🛑 TIJERA DE SEGURIDAD 🛑
            # Extraemos el nombre base sin extensión
            base_name = os.path.splitext(os.path.basename(filename))[0]
            
            # Si el nombre es absurdamente largo (más de 30 caracteres), lo cortamos.
            # Esto deja espacio suficiente para las carpetas (Marca/Tienda/Fecha) dentro de los 100 caracteres.
            if len(base_name) > 30:
                print(f"Nombre muy largo ({len(base_name)}), recortando a 30 caracteres.")
                base_name = base_name[:30]
            
            new_filename = base_name + '.webp'
            
            new_image = InMemoryUploadedFile(
                file=output_io,
                field_name='ImageField',
                name=new_filename,
                content_type='image/webp',
                size=output_io.getbuffer().nbytes,
                charset=None
            )
            
            img.close()
            print(f"--- [DEBUG] Imagen lista: {new_filename} ({new_image.size} bytes) ---")
            return new_image

    except Exception as e:
        print(f"--- [ERROR] Falló compresión: {e} ---")
        return uploaded_image

