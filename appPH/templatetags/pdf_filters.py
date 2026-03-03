import re
from django import template

register = template.Library()


@register.filter
def pdf_thumbnail(url):
    """
    Transforma una URL de Cloudinary para pedir una versión optimizada para PDF.
    Inserta transformaciones (w_400, q_60, f_auto) entre /upload/ y la versión.

    Ejemplo:
      .../image/upload/v123/path.webp
      → .../image/upload/w_400,q_60,f_auto/v123/path.webp
    """
    if not url or 'cloudinary' not in str(url):
        return url

    return re.sub(
        r'/image/upload/(v\d+/)',
        r'/image/upload/w_400,h_300,c_limit,q_60,f_auto/\1',
        str(url)
    )
