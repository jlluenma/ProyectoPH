import os
from datetime import datetime
# IMPORTA LOS MODELOS NECESARIOS AQUÍ:
from .models import Tienda, Marca
from PIL import Image,ImageOps
from io import BytesIO
from django.core.files.uploadedfile import InMemoryUploadedFile

def get_tienda_path_components(tienda_instance):
    """ Genera los componentes base de la ruta: <MARCA>/<CODIGO_TIENDA> """
    # ... (cuerpo de la función) ...
    # Asegúrate de que las propiedades (idMarcaFK.nombreMarca, codigoTienda) 
    # coincidan con tus modelos.
    if not tienda_instance or not tienda_instance.idMarcaFK:
        return 'NO_ASIGNADA', 'TIENDA_DESCONOCIDA'
        
    marca_nombre = tienda_instance.idMarcaFK.nombreMarca.upper().replace(' ', '_')
    codigo_tienda = tienda_instance.codigoTienda.upper()
    
    return marca_nombre, codigo_tienda

def evidencia_upload_path(instance, filename):
    """ Define la ruta para archivos de Evidencia: media/.../evidencias/AAAA/MM/ """
    
    # La instancia es Evidencia. Accede a la Tienda a través de la cadena de FKs
    tienda = instance.idDetalleFK.idAuditoriaFK.idTiendaFK
    marca_nombre, codigo_tienda = get_tienda_path_components(tienda)
    
    ahora = datetime.now()
    
    return os.path.join(
        marca_nombre, 
        codigo_tienda, 
        'evidencias', # Carpeta fija
        str(ahora.year), 
        f"{ahora.month:02d}", 
        filename
    )

def carnet_upload_path(instance, filename):
    """ Define la ruta para archivos de Carnet: media/.../carnets/AAAA/MM/ """
    
    # 1. Acceder a la instancia de Tienda a través de Empleado
    tienda = instance.idEmpleadoFK.idTiendaFK
    marca_nombre, codigo_tienda = get_tienda_path_components(tienda)
    
    ahora = datetime.now()
    
    return os.path.join(
        marca_nombre, 
        codigo_tienda, 
        'carnets', # Carpeta fija
        str(ahora.year), 
        f"{ahora.month:02d}", 
        filename
    )

import os
import sys
from PIL import Image, ImageOps, UnidentifiedImageError
from io import BytesIO
from django.core.files.uploadedfile import InMemoryUploadedFile

def comprimir_imagen_webp(uploaded_image):
    """
    Convierte a WebP, corrige rotación Y REDIMENSIONA para evitar PDFs gigantes.
    """
    print(f"--- [DEBUG] Iniciando procesamiento de: {uploaded_image.name} ---")

    # 1. Validar extensión
    filename = uploaded_image.name
    # Incluimos .webp para procesar también las que ya son webp pero muy grandes
    if not filename.lower().endswith(('.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.webp')):
        return uploaded_image

    try:
        # Asegurar lectura desde el inicio
        if hasattr(uploaded_image, 'seek'):
            uploaded_image.seek(0)

        # Usamos 'with' para gestionar la memoria de la imagen original
        with Image.open(uploaded_image) as img_original:
            
            # Cargar y copiar para evitar bloqueos de archivo
            img_original.load()
            img = img_original.copy()

            # 2. CORRECCIÓN DE ROTACIÓN (EXIF)
            # Esto arregla las fotos que salen volteadas
            img = ImageOps.exif_transpose(img)

            # 3. Convertir a RGB (Necesario para guardar como WebP si origen es PNG/RGBA)
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")

            # 🛑 4. REDIMENSIONADO (CRÍTICO PARA EL PDF) 🛑
            # Definimos el tamaño máximo (en píxeles) para el lado más largo.
            # 1000px es suficiente calidad para un reporte A4 y reduce el peso drásticamente.
            max_dimension = 1000 
            
            if img.width > max_dimension or img.height > max_dimension:
                # .thumbnail redimensiona la imagen IN-SITU manteniendo la proporción.
                # Es más rápido y seguro que calcular el ratio manualmente.
                img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
                print(f"--- [DEBUG] Imagen redimensionada a: {img.size} ---")

            # 5. Guardar en buffer como WebP
            output_io = BytesIO()
            # Bajamos la calidad a 75 (Estándar web/impresión ligera) para optimizar peso
            img.save(output_io, format='WEBP', quality=75, method=6)
            output_io.seek(0)

            # 6. Crear nuevo nombre y objeto
            # Aseguramos que la extensión sea .webp
            new_filename = os.path.splitext(filename)[0] + '.webp'
            
            new_image = InMemoryUploadedFile(
                file=output_io,
                field_name='ImageField',
                name=new_filename,
                content_type='image/webp',
                size=output_io.getbuffer().nbytes,
                charset=None
            )
            
            # Cerramos la copia de la imagen
            img.close()
            
            print(f"--- [DEBUG] Procesamiento finalizado. Nuevo tamaño: {new_image.size} bytes ---")
            return new_image

    except Exception as e:
        print(f"--- [ERROR] Error procesando imagen: {e} ---")
        # Si falla algo, devolvemos la imagen original para no perder datos
        return uploaded_image