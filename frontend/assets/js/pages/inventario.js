// Inventario: CRUD completo de /api/insumos/ (GET, POST, PUT, DELETE) + POST /reabastecer/
(function () {
    Layout.iniciarPagina({ roles: ['COCINERO', 'DUENO', 'ADMIN'] });

    const tabla = document.getElementById('tablaInsumos');
    const modalInsumo = new bootstrap.Modal(document.getElementById('insumoModal'));
    const modalReabastecer = new bootstrap.Modal(document.getElementById('reabastecerModal'));
    const modalEliminar = new bootstrap.Modal(document.getElementById('eliminarInsumoModal'));
    let insumos = [];
    let seleccionado = null;

    async function cargar() {
        try {
            insumos = await DA.api('/api/insumos/');
            tabla.innerHTML = insumos.map(i => `
                <tr>
                    <td class="fw-bold text-dark py-3 px-4">📦 ${DA.esc(i.nombre)}</td>
                    <td class="fw-semibold">${DA.esc(i.stock_actual)} ${DA.esc(i.unidad_medida)}</td>
                    <td class="text-muted">${DA.esc(i.stock_critico)} ${DA.esc(i.unidad_medida)}</td>
                    <td>${i.es_critico
                        ? '<span class="badge bg-danger rounded-pill px-3 py-2">Crítico</span>'
                        : '<span class="badge bg-success rounded-pill px-3 py-2">Óptimo</span>'}</td>
                    <td class="text-end px-4">
                        <button type="button" class="btn btn-sm btn-outline-primary rounded-pill me-1" data-accion="reabastecer" data-id="${i.id}">
                            <i class="bi bi-plus-lg me-1"></i> Reabastecer
                        </button>
                        <button type="button" class="btn btn-sm btn-outline-secondary rounded-pill me-1" data-accion="editar" data-id="${i.id}">
                            <i class="bi bi-pencil me-1"></i> Editar
                        </button>
                        <button type="button" class="btn btn-sm btn-outline-danger rounded-pill" data-accion="eliminar" data-id="${i.id}">
                            <i class="bi bi-trash me-1"></i> Eliminar
                        </button>
                    </td>
                </tr>`).join('') ||
                '<tr><td colspan="5" class="text-center py-4 text-muted">No hay insumos registrados en el inventario.</td></tr>';
        } catch (err) {
            tabla.innerHTML = `<tr><td colspan="5" class="text-center py-4 text-danger">${DA.esc(err.message)}</td></tr>`;
        }
    }

    // Nuevo insumo
    document.getElementById('btnNuevoInsumo').addEventListener('click', () => {
        document.getElementById('formInsumo').reset();
        document.getElementById('insumoId').value = '';
        document.getElementById('insumoModalTitulo').textContent = '✨ Registrar Nuevo Insumo';
    });

    // Acciones de la tabla
    tabla.addEventListener('click', e => {
        const boton = e.target.closest('button[data-accion]');
        if (!boton) return;
        seleccionado = insumos.find(i => String(i.id) === boton.dataset.id);
        if (boton.dataset.accion === 'reabastecer') {
            document.getElementById('reabastecerTitle').textContent = `🛒 Reabastecer: ${seleccionado.nombre}`;
            document.getElementById('reabastecerUnidad').textContent = seleccionado.unidad_medida;
            document.getElementById('formReabastecer').reset();
            modalReabastecer.show();
        } else if (boton.dataset.accion === 'editar') {
            document.getElementById('insumoModalTitulo').textContent = `✏️ Editar: ${seleccionado.nombre}`;
            document.getElementById('insumoId').value = seleccionado.id;
            document.getElementById('insumoNombre').value = seleccionado.nombre;
            document.getElementById('insumoUnidad').value = seleccionado.unidad_medida;
            document.getElementById('insumoStock').value = seleccionado.stock_actual;
            document.getElementById('insumoCritico').value = seleccionado.stock_critico;
            modalInsumo.show();
        } else if (boton.dataset.accion === 'eliminar') {
            document.getElementById('eliminarInsumoTexto').textContent =
                `¿Seguro que quieres eliminar "${seleccionado.nombre}" del inventario?`;
            modalEliminar.show();
        }
    });

    // Guardar (POST si es nuevo, PUT si se edita)
    document.getElementById('formInsumo').addEventListener('submit', async e => {
        e.preventDefault();
        const id = document.getElementById('insumoId').value;
        const cuerpo = {
            nombre: document.getElementById('insumoNombre').value.trim(),
            unidad_medida: document.getElementById('insumoUnidad').value,
            stock_actual: document.getElementById('insumoStock').value,
            stock_critico: document.getElementById('insumoCritico').value,
        };
        try {
            if (id) {
                await DA.api(`/api/insumos/${id}/`, { method: 'PUT', body: cuerpo });
                DA.notificar('Insumo actualizado.');
            } else {
                await DA.api('/api/insumos/', { method: 'POST', body: cuerpo });
                DA.notificar('Insumo registrado.');
            }
            modalInsumo.hide();
            cargar();
        } catch (err) {
            DA.notificar(err.message, 'danger');
        }
    });

    document.getElementById('formReabastecer').addEventListener('submit', async e => {
        e.preventDefault();
        try {
            const r = await DA.api(`/api/insumos/${seleccionado.id}/reabastecer/`, {
                method: 'POST', body: { cantidad: document.getElementById('reabastecerCantidad').value },
            });
            DA.notificar(`Nuevo stock de ${r.nombre}: ${r.stock_actual} ${r.unidad_medida}.`);
            modalReabastecer.hide();
            cargar();
        } catch (err) {
            DA.notificar(err.message, 'danger');
        }
    });

    document.getElementById('btnEliminarInsumo').addEventListener('click', async () => {
        try {
            await DA.api(`/api/insumos/${seleccionado.id}/`, { method: 'DELETE' });
            DA.notificar('Insumo eliminado.');
        } catch (err) {
            DA.notificar(err.message, 'danger');
        }
        modalEliminar.hide();
        cargar();
    });

    cargar();
})();
