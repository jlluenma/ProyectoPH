from datetime import date
from rest_framework import serializers
from django.db import transaction
from django.contrib.auth.models import User
from .models import (Auditoria, Evidencia, DetalleAuditoria, Pregunta, TipoAuditoria,
                      Usuario, Rol, Permiso, Carnet, ChecklistItem, ChecklistRespuesta, EvidenciaChecklist,
                      Ticket)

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


# ─── Admin Panel Serializers ────────────────────────────────────────

class AdminUsuarioEditSerializer(serializers.ModelSerializer):
    """Editar rol, estado y jefe de un usuario existente."""
    rol_nombre = serializers.ReadOnlyField(source='idRolFK.nombreRol')

    class Meta:
        model = Usuario
        fields = ('idUsuarioPK', 'idRolFK', 'estado', 'idJefeFK', 'rol_nombre', 'esDemo')
        read_only_fields = ('idUsuarioPK', 'rol_nombre', 'esDemo')

    def validate(self, data):
        instance = self.instance
        nuevo_rol = data.get('idRolFK', instance.idRolFK)
        nuevo_estado = data.get('estado', instance.estado)

        # No permitir activar usuario cuyo empleado está inactivo
        if nuevo_estado and instance.idEmpleadoFK and not instance.idEmpleadoFK.estado:
            raise serializers.ValidationError(
                {'estado': "No se puede activar un usuario cuyo empleado está inactivo."}
            )

        # Si el nuevo rol no es admin, debe tener empleado
        if nuevo_rol and nuevo_rol.nombreRol.lower() != "administrador" and not instance.idEmpleadoFK:
            raise serializers.ValidationError(
                {'idRolFK': "Este rol requiere un empleado vinculado."}
            )

        return data


class AdminUsuarioCreateSerializer(serializers.Serializer):
    """Crear usuario bypass signup. Crea User + Usuario atómicamente."""
    username = serializers.CharField(max_length=50)
    email = serializers.EmailField(required=False, allow_blank=True)
    password = serializers.CharField(write_only=True, min_length=8)
    idRolFK = serializers.PrimaryKeyRelatedField(queryset=Rol.objects.all())
    idJefeFK = serializers.PrimaryKeyRelatedField(queryset=Usuario.objects.all(), required=False, allow_null=True)

    def validate_username(self, value):
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError("Ya existe un usuario con ese nombre.")
        if Usuario.objects.filter(nombreUsuario=value).exists():
            raise serializers.ValidationError("Ya existe un usuario con ese nombre.")
        return value

    def validate_password(self, value):
        from django.contrib.auth.password_validation import validate_password as django_validate_pw
        django_validate_pw(value)
        return value

    def create(self, validated_data):
        with transaction.atomic():
            user = User.objects.create_user(
                username=validated_data['username'],
                email=validated_data.get('email', ''),
                password=validated_data['password'],
            )
            usuario = Usuario(
                user=user,
                nombreUsuario=validated_data['username'],
                email=validated_data.get('email', ''),
                idRolFK=validated_data['idRolFK'],
                idJefeFK=validated_data.get('idJefeFK'),
                estado=True,
            )
            # Bypass full_clean para admins sin empleado
            if validated_data['idRolFK'].nombreRol.lower() == "administrador":
                usuario.save()
            else:
                usuario.full_clean()
                usuario.save()
            return usuario


class AdminRolPermisosSerializer(serializers.Serializer):
    """Setear los permisos de un rol (lista de IDs)."""
    permisos = serializers.ListField(
        child=serializers.IntegerField(),
        allow_empty=True,
    )

    def validate_permisos(self, value):
        existentes = set(Permiso.objects.values_list('idPermisoPK', flat=True))
        invalidos = set(value) - existentes
        if invalidos:
            raise serializers.ValidationError(f"Permisos no encontrados: {invalidos}")
        return value


# ─── Soporte / Tickets ────────────────────────────────────────────

class TicketCreateSerializer(serializers.ModelSerializer):
    """Crear ticket de soporte (usuario)."""

    class Meta:
        model = Ticket
        fields = ('idTicketPK', 'categoria', 'prioridad', 'asunto', 'descripcion', 'captura', 'fechaCreacion')
        read_only_fields = ('idTicketPK', 'fechaCreacion')


class TicketListSerializer(serializers.ModelSerializer):
    """Listar tickets (lectura)."""
    usuario_nombre = serializers.ReadOnlyField(source='idUsuarioFK.nombreUsuario')
    categoria_display = serializers.CharField(source='get_categoria_display', read_only=True)
    prioridad_display = serializers.CharField(source='get_prioridad_display', read_only=True)
    estado_display = serializers.CharField(source='get_estado_display', read_only=True)

    class Meta:
        model = Ticket
        fields = (
            'idTicketPK', 'idUsuarioFK', 'usuario_nombre',
            'categoria', 'categoria_display',
            'prioridad', 'prioridad_display',
            'estado', 'estado_display',
            'asunto', 'descripcion', 'captura',
            'respuestaAdmin', 'fechaCreacion', 'fechaActualizacion', 'fechaCierre',
        )


class AdminTicketUpdateSerializer(serializers.ModelSerializer):
    """Admin: cambiar estado y/o responder ticket."""

    class Meta:
        model = Ticket
        fields = ('estado', 'respuestaAdmin')

    def validate_estado(self, value):
        if value not in dict(Ticket.ESTADOS):
            raise serializers.ValidationError("Estado no válido.")
        return value
