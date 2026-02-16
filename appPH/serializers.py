from datetime import date
from rest_framework import serializers
from django.db import transaction
from .models import (Auditoria, Evidencia, DetalleAuditoria, Pregunta, TipoAuditoria,
                      Usuario, Carnet, ChecklistItem, ChecklistRespuesta, EvidenciaChecklist)

class AuditoriaCreacionSerializer(serializers.ModelSerializer):

    idTipoFK = serializers.PrimaryKeyRelatedField(
        queryset=TipoAuditoria.objects.all(), 
        required=True
    )

    class Meta:
        model = Auditoria
        fields = (
            'idAuditoriaPK', 
            #'idTiendaFK', 
            'idTipoFK', 
            'observaciones',
        )
        read_only_fields = ('idAuditoriaPK',)

    def create(self, validated_data):
        # Aseguramos que la creación de la Auditoría y los Detalles sea atómica
        with transaction.atomic():
            
            # 1. Crear el objeto Auditoria (usa idGerenteFK que se pasa desde la vista)
            auditoria = Auditoria.objects.create(**validated_data)
            
            # 2. Obtener todas las preguntas activas para poblar (sin filtro por TipoAuditoria)
            preguntas_activas = Pregunta.objects.filter(estado=True)
            
            # 3. Crear los objetos DetalleAuditoria (poblamiento)
            detalles_a_crear = [
                DetalleAuditoria(
                    idAuditoriaFK=auditoria, 
                    idPreguntaFK=pregunta,
                    verificacion=False, # Valores por defecto
                    detalle="",          # Valores por defecto
                )
                for pregunta in preguntas_activas
            ]
            
            # 4. Guardado masivo de los detalles
            DetalleAuditoria.objects.bulk_create(detalles_a_crear)
            
            return auditoria

class EvidenciaSerializer(serializers.ModelSerializer):
    """ Serializador para subir archivos de evidencia. """
    
    class Meta:
        model = Evidencia
        fields = ('idEvidenciaPK', 'idDetalleFK', 'archivo', 'fechaSubido')
        read_only_fields = ('idEvidenciaPK', 'fechaSubido')
        
    def validate(self, data):
        """ 
        Replicamos la validación del modelo clean() aquí para dar una 
        respuesta clara de la API: la pregunta debe requerir evidencia.
        """
        id_detalle = data.get('idDetalleFK')
        
        if id_detalle:
            # Aseguramos que el detalle y su pregunta estén cargados
            pregunta = getattr(id_detalle, 'idPreguntaFK', None)
            
            if pregunta and not getattr(pregunta, 'requiereEvidencia', False):
                raise serializers.ValidationError({
                    'idDetalleFK': "La pregunta asociada no requiere la subida de evidencia."
                })
        
        return data

class DetalleAuditoriaSerializer(serializers.ModelSerializer):
    # La evidencia se serializa de forma anidada, aunque se guardará en otra vista.
    # Aquí solo estamos interesados en guardar la respuesta (check y detalle).
    
    class Meta:
        model = DetalleAuditoria
        fields = ('idDetallePK', 'idAuditoriaFK', 'idPreguntaFK', 'verificacion', 'detalle')
        read_only_fields = ('idDetallePK',)
        
    def validate(self, data):
        """ 
        Validación a nivel de serializador: 
        Aseguramos que la auditoría no esté finalizada antes de modificar un detalle.
        """
        id_auditoria = data.get('idAuditoriaFK')
        
        if id_auditoria and not id_auditoria.estado: # estado=False significa Finalizada
            raise serializers.ValidationError({
                'idAuditoriaFK': "No se pueden modificar detalles de una auditoría que ya ha sido finalizada."
            })
            
        return data

class UsuarioEstadoSerializer(serializers.ModelSerializer):
    # Opcional: Incluir el nombre del rol para referencia en la respuesta
    rol_nombre = serializers.ReadOnlyField(source='idRolFK.nombreRol')
    
    class Meta:
        model = Usuario
        # Solo necesitamos que el campo 'estado' sea editable
        fields = ('idUsuarioPK', 'estado', 'rol_nombre', 'idRolFK') 
        read_only_fields = ('idUsuarioPK', 'rol_nombre', 'idRolFK')

class CarnetSerializer(serializers.ModelSerializer):
    empleado_nombre = serializers.ReadOnlyField(source='idEmpleadoFK.nombres')
    
    class Meta:
        model = Carnet
        fields = ('idCarnetPK', 'idEmpleadoFK', 'fechaEmision', 
                  'fechaVencimiento', 'archivo', 'empleado_nombre', 'codigo')
        read_only_fields = ('idCarnetPK',)
        extra_kwargs = {
            'archivo': {'required': False},
            'fechaEmision': {'required': False}
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        if self.instance is not None:
            self.fields['idEmpleadoFK'].read_only = True
            self.fields['idEmpleadoFK'].required = False

    def validate(self, data):
        # Tu validación de fechas se mantiene igual
        fecha_emision = data.get('fechaEmision')
        fecha_vencimiento = data.get('fechaVencimiento')
        
        # Si editamos, usamos los valores existentes si no vienen en la data
        if self.instance:
            fecha_emision = fecha_emision or self.instance.fechaEmision
            fecha_vencimiento = fecha_vencimiento or self.instance.fechaVencimiento

        # [WORKAROUND] Si la base de datos exige NOT NULL y no se envió fechaEmision, asignamos HOY
        if not fecha_emision:
            fecha_emision = date.today()
            data['fechaEmision'] = fecha_emision

        if fecha_emision and fecha_vencimiento and fecha_vencimiento <= fecha_emision:
            raise serializers.ValidationError({
                'fechaVencimiento': "La fecha de vencimiento debe ser posterior a la fecha de emisión."
            })

        return data


class ChecklistItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChecklistItem
        fields = ('idChecklistItemPK', 'descripcion', 'requiereEvidencia',
                  'requiereFecha', 'diasValidezFecha', 'tipo', 'orden')
        read_only_fields = fields


class ChecklistRespuestaSerializer(serializers.ModelSerializer):
    item_descripcion = serializers.ReadOnlyField(source='idChecklistItemFK.descripcion')
    item_tipo = serializers.ReadOnlyField(source='idChecklistItemFK.tipo')
    item_requiereEvidencia = serializers.ReadOnlyField(source='idChecklistItemFK.requiereEvidencia')
    item_requiereFecha = serializers.ReadOnlyField(source='idChecklistItemFK.requiereFecha')
    item_diasValidez = serializers.ReadOnlyField(source='idChecklistItemFK.diasValidezFecha')
    item_orden = serializers.ReadOnlyField(source='idChecklistItemFK.orden')
    tiene_evidencia = serializers.SerializerMethodField()

    class Meta:
        model = ChecklistRespuesta
        fields = ('idChecklistRespuestaPK', 'idDetalleFK', 'idChecklistItemFK',
                  'cumple', 'fecha', 'observacion',
                  'item_descripcion', 'item_tipo', 'item_requiereEvidencia',
                  'item_requiereFecha', 'item_diasValidez', 'item_orden',
                  'tiene_evidencia')
        read_only_fields = ('idChecklistRespuestaPK', 'idDetalleFK', 'idChecklistItemFK')

    def get_tiene_evidencia(self, obj):
        return obj.evidencias_checklist.exists()


class EvidenciaChecklistSerializer(serializers.ModelSerializer):
    class Meta:
        model = EvidenciaChecklist
        fields = ('idEvidenciaChecklistPK', 'idChecklistRespuestaFK', 'archivo', 'fechaSubido')
        read_only_fields = ('idEvidenciaChecklistPK', 'fechaSubido')
