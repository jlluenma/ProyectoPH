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
    # Validación robusta
    if not tienda_instance or not hasattr(tienda_instance, 'idMarcaFK') or not tienda_instance.idMarcaFK:
        return 'NO_ASIGNADA', 'TIENDA_DESCONOCIDA'
        
    # Limpieza de strings para evitar problemas en URLs
    marca_nombre = tienda_instance.idMarcaFK.nombreMarca.upper().strip().replace(' ', '_')
    codigo_tienda = tienda_instance.codigoTienda.upper().strip().replace(' ', '')
    
    return marca_nombre, codigo_tienda

def evidencia_upload_path(instance, filename):
    """ 
    Ruta para Cloudinary: MARCA/CODIGO/evidencias/AAAA/MM/archivo.webp 
    """
    try:
        # Navegación FK: Evidencia -> Detalle -> Auditoria -> Tienda
        # Usamos getattr para evitar errores si algún paso intermedio es None
        detalle = getattr(instance, 'idDetalleFK', None)
        auditoria = getattr(detalle, 'idAuditoriaFK', None)
        tienda = getattr(auditoria, 'idTiendaFK', None)
        
        marca_nombre, codigo_tienda = get_tienda_path_components(tienda)
    except Exception:
        # Fallback de seguridad
        marca_nombre = "SIN_MARCA"
        codigo_tienda = "ERROR_RUTA"
    
    ahora = datetime.now()
    
    # 💡 CAMBIO CLAVE: Usamos f-strings con '/' forzado.
    # Cloudinary requiere '/' para crear carpetas, os.path.join podría usar '\' en entornos raros.
    return f"{marca_nombre}/{codigo_tienda}/evidencias/{ahora.year}/{ahora.month:02d}/{filename}"

def carnet_upload_path(instance, filename):
    """ 
    Ruta para Cloudinary: MARCA/CODIGO/carnets/AAAA/MM/archivo.webp 
    """
    try:
        # Navegación FK: Carnet -> Empleado -> Tienda
        empleado = getattr(instance, 'idEmpleadoFK', None)
        tienda = getattr(empleado, 'idTiendaFK', None)
        
        marca_nombre, codigo_tienda = get_tienda_path_components(tienda)
    except Exception:
        marca_nombre = "SIN_MARCA"
        codigo_tienda = "ERROR_RUTA"
    
    ahora = datetime.now()
    
    return f"{marca_nombre}/{codigo_tienda}/carnets/{ahora.year}/{ahora.month:02d}/{filename}"


# --- FUNCIÓN DE COMPRESIÓN (Tu lógica + Ajustes Memoria) ---

def comprimir_imagen_webp(uploaded_image):
    """
    Convierte a WebP en MEMORIA, corrige rotación y redimensiona.
    Devuelve un InMemoryUploadedFile listo para Cloudinary.
    """
    print(f"--- [DEBUG] Procesando imagen: {uploaded_image.name} ---")

    filename = uploaded_image.name
    # Filtro rápido de extensiones
    if not filename.lower().endswith(('.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.webp')):
        return uploaded_image

    try:
        # Asegurar lectura desde el inicio del archivo en memoria
        if hasattr(uploaded_image, 'seek'):
            uploaded_image.seek(0)

        # Abrir imagen con Pillow
        with Image.open(uploaded_image) as img_original:
            img_original.load()
            img = img_original.copy()

            # 1. Corregir rotación (EXIF) y convertir color
            img = ImageOps.exif_transpose(img)
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")

            # 2. Redimensionar (Max 1000px) - Optimización PDF
            max_dimension = 1000 
            if img.width > max_dimension or img.height > max_dimension:
                img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
                print(f"--- [DEBUG] Redimensionado a: {img.size}")

            # 3. Guardar en buffer (MEMORIA RAM - BytesIO)
            output_io = BytesIO()
            img.save(output_io, format='WEBP', quality=75, method=6)
            output_io.seek(0) # Rebobinar puntero

            # 4. Preparar nombre final .webp
            base_name = os.path.basename(filename)
            new_filename = os.path.splitext(base_name)[0] + '.webp'
            
            # 5. Crear objeto Django en memoria (Esto es lo que Cloudinary recibirá)
            new_image = InMemoryUploadedFile(
                file=output_io,
                field_name='ImageField',
                name=new_filename,
                content_type='image/webp',
                size=output_io.getbuffer().nbytes,
                charset=None
            )
            
            img.close()
            print(f"--- [DEBUG] Imagen lista para subir: {new_filename} ({new_image.size} bytes) ---")
            return new_image

    except Exception as e:
        print(f"--- [ERROR] Falló compresión: {e} ---")
        # Si falla, devolvemos la original para no perder datos
        return uploaded_image

