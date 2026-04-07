from django.db import models


class Ticket(models.Model):

    CATEGORIAS = [
        ('bug', 'Error / Bug'),
        ('mejora', 'Solicitud de mejora'),
        ('consulta', 'Consulta'),
        ('otro', 'Otro'),
    ]

    PRIORIDADES = [
        ('baja', 'Baja'),
        ('media', 'Media'),
        ('alta', 'Alta'),
    ]

    ESTADOS = [
        ('abierto', 'Abierto'),
        ('en_progreso', 'En progreso'),
        ('resuelto', 'Resuelto'),
        ('cerrado', 'Cerrado'),
    ]

    idTicketPK = models.AutoField(primary_key=True)
    idUsuarioFK = models.ForeignKey(
        'Usuario', on_delete=models.CASCADE, related_name='tickets'
    )
    categoria = models.CharField(max_length=20, choices=CATEGORIAS)
    prioridad = models.CharField(max_length=10, choices=PRIORIDADES, default='media')
    estado = models.CharField(max_length=15, choices=ESTADOS, default='abierto')
    asunto = models.CharField(max_length=150)
    descripcion = models.TextField()
    captura = models.ImageField(upload_to='soporte/capturas/', null=True, blank=True)
    respuestaAdmin = models.TextField(null=True, blank=True)
    fechaCreacion = models.DateTimeField(auto_now_add=True)
    fechaActualizacion = models.DateTimeField(auto_now=True)
    fechaCierre = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"#{self.idTicketPK} — {self.asunto} ({self.get_estado_display()})"

    class Meta:
        verbose_name = "Ticket"
        verbose_name_plural = "Tickets"
        ordering = ['-fechaCreacion']
