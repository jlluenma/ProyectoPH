from django.db import models
from django.core.exceptions import ValidationError
from django.utils.timezone import now
from django.db import transaction
from django.db.models import Count, Q, ExpressionWrapper, F, FloatField
# TODO: Aplicar la diferenciación entre VARCHAR y CHAR para optimizar la BD
class Auditoria(models.Model):
    idAuditoriaPK = models.AutoField(primary_key=True)
    idTiendaFK = models.ForeignKey('Tienda', on_delete=models.CASCADE, related_name='auditorias_tienda')
    idGerenteFK = models.ForeignKey('Usuario', on_delete=models.PROTECT, related_name='auditorias_creadas')
    idTipoFK = models.ForeignKey('TipoAuditoria',on_delete=models.PROTECT, related_name='auditorias_tipo', verbose_name='Tipo de Auditoría')

    fechaHora = models.DateTimeField(auto_now_add=True)
    version = models.IntegerField(null=True, blank=True)
    observaciones = models.TextField(null=True, blank=True)
    resultado = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    rutaArchivo = models.CharField(max_length=400, null=True, blank=True) 
    estado = models.BooleanField(default=True)

    def __str__(self):
        return f"Auditoría {self.idAuditoriaPK} - Tienda {self.idTiendaFK.codigoTienda} (v{self.version})"

    def clean(self):
        super().clean()

        # 1. Validar Gerente Asignado a la Tienda
        if not self.idTiendaFK.idGerenteFK:
            raise ValidationError("No se puede iniciar una auditoría: la tienda no tiene un gerente asignado.")
        
        # 2. Validar Rango del Resultado (de 0 a 100)
        # Se ejecuta solo si el campo 'resultado' tiene un valor
        if self.resultado is not None:
            if not (0 <= self.resultado <= 100):
                raise ValidationError({
                    'resultado': "El resultado de la auditoría debe estar entre 0 y 100."
                })
            
        auditoria_anterior = None
        if self.pk:
            try:
                # Obtenemos el estado anterior
                auditoria_anterior = Auditoria.objects.get(pk=self.pk)
            except Auditoria.DoesNotExist:
                pass
        # Si el usuario está intentando cambiar el estado de ACTIVO (True) a CERRADO (False)
        if auditoria_anterior and auditoria_anterior.estado == True and self.estado == False:
            
            # --- CONSULTA CRÍTICA ---
            # 1. Encontrar todos los DetalleAuditoria asociados a esta auditoría 
            # 2. Donde la Pregunta asociada REQUIERA EVIDENCIA (idPreguntaFK__requiereEvidencia=True)
            # 3. Y que NO tengan evidencias subidas (archivos_adjuntos__isnull=True)
            
            detalles_sin_evidencia_requerida = self.items_auditoria.filter(
                idPreguntaFK__requiereEvidencia=True
            ).annotate(
                num_evidencias=models.Count('archivos_adjuntos') # Contar cuántas evidencias tiene
            ).filter(
                num_evidencias=0, # Filtrar aquellos que tienen cero evidencias
                verificacion=False # Solo nos preocupa la evidencia si no cumple, o si cumple pero no hay detalle. 
                                   # Para simplificar, asumiremos que SIEMPRE se requiere evidencia si la pregunta lo exige.
            )
            
            # Si el DetalleAuditoria requiere evidencia Y el campo 'detalle' (observaciones) está vacío
            # Si la pregunta no se cumplió (verificacion=False) O el detalle está vacío
            # Simplificaremos al requisito: DEBE haber evidencia si la pregunta lo pide.
            
            # Buscamos detalles que requieran evidencia y no tengan ninguna asociada.
            detalles_sin_evidencia_requerida = self.items_auditoria.filter(
                idPreguntaFK__requiereEvidencia=True
            ).annotate(
                num_evidencias=models.Count('archivos_adjuntos')
            ).filter(
                num_evidencias=0
            ).exclude(
                detalle__isnull=False, detalle__gt='' # Excluir si tiene texto en el detalle (observaciones)
            )

            if detalles_sin_evidencia_requerida.exists():
                # Obtenemos las descripciones de las preguntas faltantes
                preguntas_faltantes = [d.idPreguntaFK.descripcionPregunta for d in detalles_sin_evidencia_requerida[:3]]
                
                error_mensaje = (
                    f"No se puede finalizar la auditoría. Faltan evidencias o comentarios para {detalles_sin_evidencia_requerida.count()} "
                    f"preguntas requeridas. Ej: {', '.join(preguntas_faltantes)}"
                )
                
                raise ValidationError({
                    'estado': error_mensaje
                })

    def save(self, *args, **kwargs):
        
        # 1. PRE-GUARDADO: Determinar el estado anterior (solo si el objeto ya existe)
        auditoria_anterior = None
        if self.pk:
            try:
                # Obtenemos el objeto actual de la base de datos
                auditoria_anterior = Auditoria.objects.get(pk=self.pk)
            except Auditoria.DoesNotExist:
                # Si no existe, es una creación, se maneja abajo.
                pass

        # Iniciar Transacción Atómica
        with transaction.atomic():
            
            # ... (Lógica de Versión y full_clean() - Mantenemos los pasos anteriores) ...
            if not self.version:
                ultima = Auditoria.objects.filter(idTiendaFK=self.idTiendaFK).order_by('-version').first()
                self.version = (ultima.version + 1) if ultima and ultima.version else 1
            
            self.full_clean()

            if auditoria_anterior and auditoria_anterior.estado == True and self.estado == False:
            # 3a. EJECUTAR EL CÁLCULO
                self.resultado = self.calcular_resultado_final()
            
            # Desactivar Auditorías Antiguas Activas (si es una nueva versión)
            Auditoria.objects.filter(
                idTiendaFK=self.idTiendaFK,
                version=self.version,
                estado=True
            ).exclude(pk=self.pk).update(estado=False)
            
            # 2. CONTROL DE PERSISTENCIA DEL RESULTADO (CRÍTICO)
            # Solo si la auditoría EXISTÍA y el ESTADO está CAMBIANDO de ACTIVO (True) a CERRADO (False)
            if auditoria_anterior and auditoria_anterior.estado == True and self.estado == False:
                
                # EJECUTA EL CÁLCULO
                self.resultado = self.calcular_resultado_final()
                
            # 3. Guardar la Auditoría
            super().save(*args, **kwargs)

    def calcular_resultado_final(self):
        """
        Calcula el porcentaje de aprobación: (Checks / Total Preguntas) * 100
        """
        # Usamos el related_name='items_auditoria' para acceder a los detalles
        total_preguntas = self.items_auditoria.count()
        
        if total_preguntas == 0:
            return 0.00

        # Contamos cuántos detalles tienen verificacion=True (el check)
        respuestas_positivas = self.items_auditoria.filter(verificacion=True).count()
        
        porcentaje = (respuestas_positivas / total_preguntas) * 100
        
        return round(porcentaje, 2)

    class Meta:
        verbose_name = "Auditoría"
        verbose_name_plural = "Auditorías"
        ordering = ['-fechaHora']
        # Única Auditoria activa por Tienda y Versión: Se puede forzar con unique_together
        constraints = [
            models.UniqueConstraint(
                fields=['idTiendaFK', 'version'], 
                condition=models.Q(estado=True), 
                name='unique_active_audit_version'
            )
        ]