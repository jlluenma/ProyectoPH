# appPH/utils.py (CONTENIDO DEL NUEVO ARCHIVO)
import os
from datetime import datetime
# IMPORTA LOS MODELOS NECESARIOS AQUÍ:
from .models import Tienda, Marca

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

