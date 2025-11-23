$(document).ready(function() {
        // Obtiene el ID de la auditoría de la plantilla de Django
        const auditoriaId = "{{ auditoria.idAuditoriaPK }}";

        // Función para obtener el token CSRF de la cookie (necesario para POST/PATCH)
        function getCookie(name) {
            let cookieValue = null;
            if (document.cookie && document.cookie !== '') {
                const cookies = document.cookie.split(';');
                for (let i = 0; i < cookies.length; i++) {
                    const cookie = cookies[i].trim();
                    if (cookie.substring(0, name.length + 1) === (name + '=')) {
                        cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                        break;
                    }
                }
            }
            return cookieValue;
        }
        const csrftoken = getCookie('csrftoken');
        
        const statusMessage = $('#status-mensaje'); // Referencia al mensaje de estado
        
        // 1. FUNCIÓN CENTRAL: Actualiza un DetalleAuditoria (una respuesta)
        function updateDetalle(pk, field, value) {
            const data = {};
            // Usamos PATCH para enviar solo el campo que cambia
            data[field] = value; 

            statusMessage.text('Guardando...'); // Feedback instantáneo

            $.ajax({
                url: "{% url 'detalle-auditoria-update' pk=0 %}".replace('/0/', '/' + pk + '/'),
                type: 'PATCH', // Usamos PATCH para actualización parcial
                contentType: 'application/json',
                data: JSON.stringify(data),
                headers: { 'X-CSRFToken': csrftoken },
                success: function(response) {
                    statusMessage.text('✅ Respuesta guardada.');
                    // Desaparece el mensaje después de un tiempo
                    setTimeout(() => statusMessage.text(''), 1500); 
                },
                error: function(xhr) {
                    let errorMsg = 'Error al guardar la respuesta.';
                    if (xhr.responseJSON) {
                        errorMsg += ' ' + JSON.stringify(xhr.responseJSON);
                    }
                    statusMessage.text('❌ ' + errorMsg).css('color', 'red');
                }
            });
        }

        // --- Event Listeners para Respuestas ---
        
        // Actualizar 'verificacion' al hacer clic en el checkbox
        $('.respuesta-check').on('change', function() {
            const pk = $(this).data('detalle-pk');
            const isChecked = $(this).is(':checked');
            updateDetalle(pk, 'verificacion', isChecked);
        });

        // Actualizar 'detalle' al escribir en el textarea (al perder el foco, evento 'blur')
        $('.respuesta-detalle').on('blur', function() {
            const pk = $(this).data('detalle-pk');
            const text = $(this).val();
            // Solo guardar si el texto tiene contenido para evitar spam de peticiones
            if (text.trim() !== '') {
                updateDetalle(pk, 'detalle', text);
            }
        });

        // 2. FUNCIÓN FINALIZAR: Llama al endpoint POST para finalizar
        $('#finalizarAuditoriaBtn').click(function() {
            // Confirmación de seguridad
            if (!confirm("¿Está seguro de que desea finalizar la auditoría? Esta acción es irreversible.")) {
                return;
            }

            statusMessage.text('Finalizando auditoría... Calculando resultado.').css('color', 'orange');
            
            $.ajax({
                url: "{% url 'auditoria-finalizar' pk=0 %}".replace('/0/', '/' + auditoriaId + '/'),
                type: 'POST', 
                headers: { 'X-CSRFToken': csrftoken },
                success: function(response) {
                    statusMessage.html(`✅ **Auditoría Finalizada.** Resultado: **${response.resultado_final}**`)
                                 .css('color', 'green');
                    
                    // Deshabilitar la edición y el botón de finalizar
                    $('.respuesta-check, .respuesta-detalle').prop('disabled', true);
                    $('#finalizarAuditoriaBtn').prop('disabled', true);
                    
                    // Opcional: Redirigir al panel después de un retraso
                    setTimeout(() => {
                        window.location.href = "{% url 'panelauditorias' %}";
                    }, 3000);

                },
                error: function(xhr) {
                    let errorMsg = 'Error al finalizar la auditoría.';
                    if (xhr.responseJSON && xhr.responseJSON.error) {
                        errorMsg = xhr.responseJSON.error;
                    } else if (xhr.responseJSON) {
                        errorMsg += ' ' + JSON.stringify(xhr.responseJSON);
                    }
                    statusMessage.text('❌ ' + errorMsg).css('color', 'red');
                }
            });
        });
    });