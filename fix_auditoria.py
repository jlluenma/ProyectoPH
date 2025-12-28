
import os

target = r"c:\Users\JORGE\Documents\PizzaHut\ProyectoPH\templates\html\auditoria.html"

content = r"""{% extends 'base.html' %}
{% load static %}
{% block content %}

<!-- Encabezado -->
<div class="mb-8">
    <div class="flex items-center gap-2 text-sm text-gray-500 mb-1">
        <span>Auditorías</span> / <span class="text-pizza-red font-medium">En Curso</span>
    </div>
    <h1 class="text-3xl font-bold text-gray-900">
        Auditoría Tienda {{ auditoria.idTiendaFK.codigoTienda }}
    </h1>
    <p class="text-gray-500 mt-1">{{ auditoria.idTiendaFK.distrito }}</p>
</div>

<!-- Mensaje Flotante -->
<div id="status-mensaje"
    class="fixed bottom-4 right-4 z-50 bg-gray-800 text-white px-6 py-3 rounded-lg shadow-lg text-sm font-medium hidden transition-opacity duration-300">
</div>

<div id="cuestionario" class="space-y-10">

    {% for categoria in categorias_agrupadas %}
    <section>
        <!-- Título Categoría Sticky -->
        <div class="sticky top-16 z-40 bg-gray-50/95 backdrop-blur py-3 border-b border-gray-200 mb-4 shadow-sm">
            <h2 class="text-xl font-bold text-gray-800 flex items-center gap-2">
                <span class="w-1.5 h-6 bg-pizza-red rounded-full"></span>
                {{ categoria.nombre }}
            </h2>
        </div>

        <div class="space-y-4">
            {% for detalle in categoria.detalles %}
            {% with requiere_evidencia=detalle.idPreguntaFK.requiereEvidencia %}

            <div id="detalle-{{ detalle.idDetallePK }}"
                class="bg-white rounded-xl shadow-sm border border-gray-200 p-6 hover:shadow-md transition-shadow duration-200">

                <div class="grid grid-cols-1 lg:grid-cols-12 gap-6">

                    <!-- Columna Pregunta y Opciones -->
                    <div class="lg:col-span-7">
                        <div class="flex justify-between items-start gap-2 mb-4">
                            <h3 class="text-base font-medium text-gray-900 leading-snug">
                                {{ detalle.idPreguntaFK.descripcionPregunta }}
                            </h3>
                            {% if requiere_evidencia %}
                            <span
                                class="shrink-0 inline-flex items-center px-2.5 py-0.5 rounded-md text-xs font-bold bg-orange-100 text-orange-700 border border-orange-200">
                                FOTO
                            </span>
                            {% endif %}
                        </div>

                        <!-- 🟢 NUEVOS CONTROLES: ÍCONOS SVG GRIS OSCURO -->
                        <div class="flex flex-wrap gap-2">

                            <!-- Opción 1: CUMPLE (Check) -->
                            <label class="cursor-pointer">
                                <input type="radio" name="verificacion_{{ detalle.idDetallePK }}" value="1"
                                    class="respuesta-radio peer sr-only" data-detalle-pk="{{ detalle.idDetallePK }}"
                                    {% if detalle.verificacion == 1 %}checked{% endif %}>
                                <div
                                    class="px-4 py-2 rounded-lg border border-gray-200 bg-white text-gray-700 text-sm font-medium transition-all flex items-center gap-2
                                            peer-checked:bg-green-50 peer-checked:text-green-800 peer-checked:border-green-500 hover:bg-gray-50">
                                    <!-- Ícono Check SVG Gris Oscuro -->
                                    <svg xmlns="http://www.w3.org/2000/svg" class="h-5 w-5 text-gray-600" fill="none"
                                        viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                                        <path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7" />
                                    </svg>
                                    Cumple
                                </div>
                            </label>

                            <!-- Opción 2: NO CUMPLE (Equis) -->
                            <label class="cursor-pointer">
                                <input type="radio" name="verificacion_{{ detalle.idDetallePK }}" value="2"
                                    class="respuesta-radio peer sr-only" data-detalle-pk="{{ detalle.idDetallePK }}"
                                    {% if detalle.verificacion == 2 %}checked{% endif %}>
                                <div
                                    class="px-4 py-2 rounded-lg border border-gray-200 bg-white text-gray-700 text-sm font-medium transition-all flex items-center gap-2
                                            peer-checked:bg-red-50 peer-checked:text-red-800 peer-checked:border-red-500 hover:bg-gray-50">
                                    <!-- Ícono X SVG Gris Oscuro -->
                                    <svg xmlns="http://www.w3.org/2000/svg" class="h-5 w-5 text-gray-600" fill="none"
                                        viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                                        <path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12" />
                                    </svg>
                                    No Cumple
                                </div>
                            </label>

                            <!-- Opción 3: NO APLICA (Guión) -->
                            <label class="cursor-pointer">
                                <input type="radio" name="verificacion_{{ detalle.idDetallePK }}" value="3"
                                    class="respuesta-radio peer sr-only" data-detalle-pk="{{ detalle.idDetallePK }}"
                                    {% if detalle.verificacion == 3 %}checked{% endif %}>
                                <div
                                    class="px-4 py-2 rounded-lg border border-gray-200 bg-white text-gray-700 text-sm font-medium transition-all flex items-center gap-2
                                            peer-checked:bg-gray-100 peer-checked:text-gray-900 peer-checked:border-gray-500 hover:bg-gray-50">
                                    <!-- Ícono Guión SVG Gris Oscuro -->
                                    <svg xmlns="http://www.w3.org/2000/svg" class="h-5 w-5 text-gray-600" fill="none"
                                        viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                                        <path stroke-linecap="round" stroke-linejoin="round" d="M20 12H4" />
                                    </svg>
                                    No Aplica
                                </div>
                            </label>

                        </div>
                    </div>

                    <!-- Columna Observación y Foto -->
                    <div class="lg:col-span-5 flex flex-col gap-3 border-l lg:pl-6 border-gray-100">

                        <textarea
                            class="respuesta-detalle w-full p-3 border border-gray-300 rounded-lg focus:ring-red-500 focus:border-red-500 text-base shadow-sm"
                            rows="2" data-detalle-pk="{{ detalle.idDetallePK }}"
                            placeholder="Escribe una observación aquí...">{{ detalle.detalle|default_if_none:"" }}</textarea>

                        {% if requiere_evidencia %}
                        <div class="form-evidencia bg-orange-50 rounded-lg p-3 border border-orange-100"
                            data-detalle-pk="{{ detalle.idDetallePK }}">
                            <div class="flex items-center gap-2">
                                <!-- 
                                    🛑 FIX: Se eliminó el botón manual. 
                                    El input ahora ocupa todo el ancho y se ve más limpio.
                                -->
                                <input type="file" class="input-archivo block w-full text-xs text-gray-500 
                                       file:mr-2 file:py-2 file:px-4 file:rounded-md file:border-0 
                                       file:text-xs file:font-bold file:bg-white file:text-orange-700 
                                       hover:file:bg-orange-50 cursor-pointer"
                                    data-detalle-pk="{{ detalle.idDetallePK }}" accept="image/*" capture="environment">
                                <!-- 'capture' optimiza para cámara móvil -->
                            </div>
                            <p class="evidencia-mensaje text-[10px] mt-1 font-semibold h-3"
                                id="evidencia-msg-{{ detalle.idDetallePK }}"></p>
                        </div>
                        {% endif %}
                    </div>

                </div>
            </div>
            {% endwith %}
            {% endfor %}
        </div>
    </section>
    {% endfor %}
</div>

<!-- Botones de Acción -->
<div class="mt-12 mb-20 flex justify-end gap-4 border-t pt-6">
    <button type="button" id="cancelarAuditoriaBtn"
        class="bg-white hover:bg-gray-100 text-gray-700 font-bold py-3 px-6 rounded-xl border border-gray-300 shadow-sm transition flex items-center gap-2">
        Cancelar Auditoría
    </button>
    <button type="button" id="finalizarAuditoriaBtn"
        class="bg-pizza-red hover:bg-red-700 text-white text-lg font-bold py-3 px-8 rounded-xl shadow-lg transition flex items-center gap-2">
        Finalizar Auditoría
    </button>
</div>

<script src="https://code.jquery.com/jquery-3.6.0.min.js"></script>
<script>
    $(document).ready(function () {
        console.log("Script de Auditoría Cargado Correctamente");

        const auditoriaId = "{{ auditoria.idAuditoriaPK }}";
        const statusMessage = $('#status-mensaje');

        function showToast(msg, type) {
            statusMessage.removeClass('bg-red-700 bg-green-600 bg-gray-800 text-white hidden');
            if (type === 'error') statusMessage.addClass('bg-red-700 text-white');
            else if (type === 'success') statusMessage.addClass('bg-green-600 text-white');
            else statusMessage.addClass('bg-gray-800 text-white');

            statusMessage.html(msg).fadeIn();
            if (type !== 'error') setTimeout(() => statusMessage.fadeOut(), 3000);
        }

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

        // --- ACTUALIZACIÓN AJAX ---

        function updateDetalle(pk, field, value) {
            const data = { [field]: value };

            $.ajax({
                url: "{% url 'detalle-auditoria-update' pk=0 %}".replace('/0/', '/' + pk + '/'),
                type: 'PATCH',
                contentType: 'application/json',
                data: JSON.stringify(data),
                headers: { 'X-CSRFToken': csrftoken },
                success: function (response) {
                    console.log("Guardado OK");
                },
                error: function (xhr) {
                    showToast('Error al guardar respuesta.', 'error');
                }
            });
        }

        // Event Listener para RADIO BUTTONS
        $('.respuesta-radio').on('change', function () {
            const pk = $(this).data('detalle-pk');
            const value = $(this).val();
            updateDetalle(pk, 'verificacion', parseInt(value));
        });

        // Event Listener para TEXTAREA
        $('.respuesta-detalle').on('blur', function () {
            const pk = $(this).data('detalle-pk');
            updateDetalle(pk, 'detalle', $(this).val());
        });

        // 🛑 FIX: Subir Evidencia AUTOMÁTICA al cambiar el input
        // Se cambió el selector de .btn-subir-evidencia a .input-archivo
        $('.input-archivo').on('change', function (event) {
            const fileInput = this;

            // Si el usuario cancela la selección, no hacemos nada
            if (fileInput.files.length === 0) {
                return;
            }

            const pk = $(this).data('detalle-pk');
            const formData = new FormData();
            formData.append('idDetalleFK', pk);
            formData.append('archivo', fileInput.files[0]);

            const msgEl = $('#evidencia-msg-' + pk);
            msgEl.text('Subiendo...').css('color', 'orange');

            $.ajax({
                url: "{% url 'evidencia-create' %}",
                type: 'POST',
                contentType: false,
                processData: false,
                data: formData,
                headers: { 'X-CSRFToken': csrftoken },
                success: function () {
                    msgEl.text('Imagen guardada').css('color', 'green');
                    showToast('Imagen subida', 'success');
                },
                error: function () {
                    msgEl.text('Error al subir').css('color', 'red');
                    showToast('Error al subir imagen', 'error');
                }
            });
        });

        // Finalizar Auditoría
        $('#finalizarAuditoriaBtn').click(function () {
            console.log("Botón Finalizar Clickado");
            showToast('Finalizando...', 'info');

            $.ajax({
                url: "{% url 'auditoria-finalizar' pk=0 %}".replace('/0/', '/' + auditoriaId + '/'),
                type: 'POST',
                headers: { 'X-CSRFToken': csrftoken },
                success: function (response) {
                    showToast(`Finalizada! Resultado: ${response.resultado_final}%`, 'success');
                    setTimeout(() => window.location.href = "{% url 'panelauditorias' %}", 2000);
                },
                error: function (xhr) {
                    let msg = 'Error al finalizar';
                    if (xhr.responseJSON) {
                        if (xhr.responseJSON.error) {
                            msg = xhr.responseJSON.error;
                        } else {
                            const keys = Object.keys(xhr.responseJSON);
                            if (keys.length > 0) {
                                const firstKey = keys[0];
                                const firstError = xhr.responseJSON[firstKey];
                                msg = `${firstKey}: ${Array.isArray(firstError) ? firstError[0] : firstError}`;
                            } else {
                                msg = "Verifique datos obligatorios (Faltan comentarios o fotos)";
                            }
                        }
                    }
                    showToast(msg, 'error');
                }
            });
        });

        // Cancelar Auditoría
        $('#cancelarAuditoriaBtn').click(function () {
            if (!confirm("¿Cancelar y borrar todo?")) return;
            $.ajax({
                url: "{% url 'auditoria-cancelar' pk=0 %}".replace('/0/', '/' + auditoriaId + '/'),
                type: 'DELETE',
                headers: { 'X-CSRFToken': csrftoken },
                success: function () {
                    window.location.href = "{% url 'panelauditorias' %}";
                },
                error: function (xhr) {
                    let msg = "Error al cancelar.";
                    if (xhr.responseJSON && xhr.responseJSON.error) {
                        msg = xhr.responseJSON.error;
                    }

                    // Si ya estaba cerrada o no encontrada (400/404), redirigimos igual para sacar al usuario
                    if (xhr.status === 400 || xhr.status === 404) {
                        alert(msg + "\nSerás redirigido al panel.");
                        window.location.href = "{% url 'panelauditorias' %}";
                    } else {
                        // Otros errores (500, etc.) solo mostramos mensaje
                        showToast(msg, 'error');
                    }
                }
            });
        });
    });
</script>
{% endblock content %}"""

try:
    with open(target, "w", encoding='utf-8') as f:
        f.write(content)
    print("SUCCESS: File overwritten.")
except Exception as e:
    print(f"ERROR: {e}")
