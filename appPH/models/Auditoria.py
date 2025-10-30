from django.db import models
from django.core.exceptions import ValidationError
from django.utils import timezone

class Auditoria(models.Model):
    idAuditoriaPK = models.AutoField(primary_key=True)
    idTiendaFK = models.ForeignKey('Tienda', on_delete=models.CASCADE, related_name='auditorias')
    
    # TODO: Al emprimir el reporte hacer que salga el nombre del gerente de área correspondiente a la tienda
    # y el nombre del gerente en turno
    idGerenteFK = models.ForeignKey(
        'Usuario', 
        on_delete=models.PROTECT, # Usar PROTECT, ya que queremos el registro del gerente en el histórico
        related_name='auditorias_gerenciadas'
    ) 

    fechaHora = models.DateTimeField(auto_now_add=True)
    version = models.IntegerField()
    tipo = models.CharField(max_length=100)
    observaciones = models.TextField(null=True, blank=True)
    #resultado = models.SmallIntegerField()
    resultado = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    rutaArchivo = models.CharField(max_length=400, null=True, blank=True)
    estado = models.BooleanField(default=True)

    def __str__(self):
        return f"Auditoría {self.idAuditoriaPK} - Tienda {self.idTiendaFK.codigoTienda} (v{self.version})"

    def clean(self):
        super().clean()

        # 1️⃣ Validar que la tienda tenga gerente (La tienda debe tener un gerente para iniciar)
        if not self.idTiendaFK.idGerenteFK:
            raise ValidationError("No se puede iniciar una auditoría: la tienda no tiene un gerente asignado.")
        
        

        # 2️⃣ Validar que no haya otra auditoría activa para la misma tienda y versión
        auditorias_abiertas = Auditoria.objects.filter(
            idTiendaFK=self.idTiendaFK,
            version=self.version,
            estado=True
        ).exclude(pk=self.pk)
        if auditorias_abiertas.exists():
            raise ValidationError(
                {'estado': "Ya existe una auditoría activa (versión) para esta tienda."}
            )

        # 3️⃣ Validar resultado (de 0 a 100)
        if self.resultado is not None:
            if not (0 <= self.resultado <= 100):
                raise ValidationError({
            'resultado': "El resultado de la auditoría debe estar entre 0 y 100."
            })


        # 4️⃣ Validar tipo no vacío
        if not self.tipo.strip():
            raise ValidationError(
                {'tipo': "Debe especificarse el tipo de auditoría (operativa, sanitaria, etc.)."}
            )
            
        # 5️⃣ Si idGerenteFK no está seteado, se usará el de la tienda.
        # Esto se puede hacer en el save() o aquí. Aquí solo validamos que si se establece manualmente, exista.
        if self.idGerenteFK and self.idGerenteFK.pk != self.idTiendaFK.idGerenteFK.pk:
            # Esta es una regla opcional: Si la auditoría está dirigida a un gerente distinto 
            # del actual de la tienda, podrías necesitar una validación adicional aquí.
            pass


    def save(self, *args, **kwargs):
        self.full_clean()

        # 💡 Implementación de Asignación: 
        # Asegura que idGerenteFK siempre se registre como el gerente de la tienda en ese momento.
        if not self.idGerenteFK: # Solo si aún no tiene un valor (podría ser asignado en forms/admin)
            self.idGerenteFK = self.idTiendaFK.idGerenteFK
            
        # 🔥 Marcar auditorías antiguas (misma tienda y versión) como inactivas
        Auditoria.objects.filter(
            idTiendaFK=self.idTiendaFK,
            version=self.version,
            estado=True
        ).exclude(pk=self.pk).update(estado=False)

        super().save(*args, **kwargs)

    class Meta:
        verbose_name = "Auditoría"
        verbose_name_plural = "Auditorías"
        ordering = ['-fechaHora']
        # 💡 Única Auditoria activa por Tienda y Versión: Se puede forzar con unique_together
        constraints = [
            models.UniqueConstraint(
                fields=['idTiendaFK', 'version'], 
                condition=models.Q(estado=True), 
                name='unique_active_audit_version'
            )
        ]