$(document).ready(function() {
            // Función para obtener el token CSRF de la cookie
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

            $('#iniciarAuditoriaBtn').click(function() {
                const tipoId = $('#tipoAuditoria').val();
                const observaciones = $('#observaciones').val();
                
                // 1. Crear el objeto de datos para el POST
                const data = {
                    idTipoFK: tipoId,
                    observaciones: observaciones,
                    // idTiendaFK y idGerenteFK se auto-generan en la vista API
                };

                $('#mensaje').text('Iniciando auditoría...');

                // 2. Llamada POST a la API para crear la Auditoría
                $.ajax({
                    url: "{% url 'auditoria-list-create' %}", // Endpoint: /api/auditorias/
                    type: 'POST',
                    contentType: 'application/json',
                    data: JSON.stringify(data),
                    headers: { 'X-CSRFToken': csrftoken },
                    success: function(response) {
                        $('#mensaje').text('Auditoría iniciada: ' + response.id);
                        
                        // 3. Redirección a la vista de respuesta con el ID de la nueva Auditoría
                        const auditoriaId = response.id;
                        // Usa la URL que definimos antes: /auditoria/<pk>/responder/
                        window.location.href = "{% url 'auditoria_responder' pk=0 %}".replace('/0/', '/' + auditoriaId + '/');
                    },
                    error: function(xhr) {
                        let errorMsg = 'Error al iniciar auditoría.';
                        if (xhr.responseJSON && xhr.responseJSON.non_field_errors) {
                            errorMsg = xhr.responseJSON.non_field_errors.join(' ');
                        } else if (xhr.responseJSON) {
                            errorMsg = JSON.stringify(xhr.responseJSON);
                        }
                        $('#mensaje').text(errorMsg).css('color', 'red');
                    }
                });
            });
        });

        console.log("Se usa panel-auditorias.js");