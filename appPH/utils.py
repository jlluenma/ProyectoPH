import os
from datetime import datetime
# IMPORTA LOS MODELOS NECESARIOS AQUÍ:
from .models import Tienda, Marca
from PIL import Image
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

def comprimir_imagen_webp(uploaded_image):
    """
    Convierte imagen a WebP y optimiza. Incluye Logs de depuración.
    """
    print(f"--- [DEBUG] Iniciando conversión para: {uploaded_image.name} ---")
    
    # 1. Validar extensión
    filename = uploaded_image.name
    if not filename.lower().endswith(('.jpg', '.jpeg', '.png', '.bmp', '.tiff')):
        print(f"--- [DEBUG] Formato no soportado para conversión. Se guarda original. ---")
        return uploaded_image

    try:
        # 2. Asegurar lectura desde el inicio
        if hasattr(uploaded_image, 'seek'):
            uploaded_image.seek(0)

        # 3. Abrir imagen
        img = Image.open(uploaded_image)
        
        # 4. Convertir a RGB si es necesario
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")

        # 5. Guardar en buffer como WebP
        output_io = BytesIO()
        img.save(output_io, format='WEBP', quality=80, method=6)
        output_io.seek(0) # Volver al inicio del buffer para leerlo

        # 6. Crear nuevo nombre
        new_filename = os.path.splitext(filename)[0] + '.webp'

        # 7. Crear el nuevo objeto de archivo Django
        new_image = InMemoryUploadedFile(
            file=output_io,
            field_name='ImageField',
            name=new_filename,
            content_type='image/webp',
            size=output_io.getbuffer().nbytes, # Tamaño real de los datos
            charset=None
        )
        
        print(f"--- [DEBUG] Conversión EXITOSA. Nuevo nombre: {new_filename} ---")
        return new_image

    except Exception as e:
        print(f"--- [DEBUG] ERROR CRÍTICO en conversión: {e} ---")
        # Si falla, devolvemos el original para no perder el dato
        return uploaded_image
