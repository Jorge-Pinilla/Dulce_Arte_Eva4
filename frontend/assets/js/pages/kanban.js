// Tablero Kanban: GET /api/pedidos/, PATCH /actualizar_kanban/, DELETE /api/pedidos/{id}/
(function () {
    const usuario = Layout.iniciarPagina({ roles: ['VENDEDOR', 'COCINERO', 'DUENO', 'ADMIN'] });
    const puedeMover = ['COCINERO', 'DUENO', 'ADMIN'].includes(usuario.role);
    const puedeEliminar = puedeMover;

    const ESTADOS = [
        ['RECIBIDO', 'Recibido', 'recibido'],
        ['PREPARACION', 'En Preparación', 'preparacion'],
        ['HORNEADO', 'Horneado / Decorado', 'horneado'],
        ['CALIDAD', 'Control de Calidad', 'calidad'],
        ['LISTO', 'Listo para Despacho', ''],
    ];
    const contenedor = document.getElementById('kanbanContainer');
    let pedidoAEliminar = null;

    function tarjeta(p, clase) {
        const opciones = ESTADOS.map(([val, nom]) =>
            `<option value="${val}" ${p.estado === val ? 'selected' : ''}>${nom}</option>`).join('');
        const pie = puedeMover ? `
            <div class="mt-auto pt-2 border-top border-dark border-opacity-10">
                <label class="form-label text-muted mb-1" style="font-size: 0.65rem; font-weight: 700; letter-spacing: 0.5px;">MOVER A ESTADO:</label>
                <select class="form-select form-select-sm estado-select fw-semibold text-dark shadow-none border-secondary-subtle bg-white" data-pedido-id="${p.id}">${opciones}</select>
            </div>` : `
            <div class="mt-auto pt-2 border-top border-dark border-opacity-10 text-center">
                <span class="text-muted d-block mt-1" style="font-size: 0.7rem; font-weight: 700; letter-spacing: 0.5px;"><i class="bi bi-eye-fill"></i> VISTA DE LECTURA</span>
            </div>`;
        return `
        <div class="card whiteboard-postit ${clase ? 'postit-' + clase : 'bg-light'}">
            <div class="postit-magnet ${clase ? 'magnet-' + clase : 'bg-dark'}"></div>
            ${puedeEliminar ? `<button type="button" class="btn-close position-absolute top-0 end-0 m-2 shadow-none btn-eliminar" style="font-size: 0.75rem; z-index: 5;" data-pedido-id="${p.id}" title="Eliminar pedido"></button>` : ''}
            <div class="d-flex justify-content-between align-items-center mb-1 pe-4 pt-1">
                <span class="badge bg-white text-dark fw-bold border shadow-sm" style="font-size: 0.75rem;">#${p.id}</span>
                <small class="text-muted fw-semibold" style="font-size: 0.75rem;">📅 ${DA.formatoFecha(p.fecha_entrega)}</small>
            </div>
            <h5 class="fw-bold font-handwritten mb-1">🎂 ${DA.esc(p.producto_nombre)}</h5>
            <p class="small text-dark mb-2" style="font-size: 0.85rem;">👤 Cliente: <strong>${DA.esc(p.nombre_cliente || p.cliente_nombre)}</strong></p>
            <div class="p-2 rounded-2 small text-secondary mb-3 border border-dark border-opacity-10 bg-white bg-opacity-50" style="font-size: 0.8rem; font-style: italic;">
                "${DA.esc(p.detalles_diseno)}"
            </div>
            ${pie}
        </div>`;
    }

    async function cargar() {
        contenedor.classList.add('cargando');
        try {
            const pedidos = await DA.api('/api/pedidos/?ordering=fecha_entrega');
            contenedor.innerHTML = ESTADOS.map(([val, nom, clase]) => {
                const tarjetas = pedidos.filter(p => p.estado === val).map(p => tarjeta(p, clase)).join('');
                return `
                <div class="col-md-3 px-2" style="min-width: 310px;">
                    <div class="d-flex flex-column h-100 shadow-sm rounded-4">
                        <div class="column-header ${clase ? 'header-' + clase : 'bg-dark text-white'}">${nom}</div>
                        <div class="column-body p-3 d-flex flex-column gap-4 flex-grow-1 overflow-y-auto" style="max-height: 62vh;">
                            ${tarjetas || '<p class="text-muted small text-center mt-3 mb-0">Sin pedidos</p>'}
                        </div>
                    </div>
                </div>`;
            }).join('');
        } catch (err) {
            DA.notificar(err.message, 'danger');
        } finally {
            contenedor.classList.remove('cargando');
        }
    }

    // Cambiar estado (delegación de eventos)
    contenedor.addEventListener('change', async e => {
        if (!e.target.classList.contains('estado-select')) return;
        const id = e.target.dataset.pedidoId;
        try {
            const p = await DA.api(`/api/pedidos/${id}/actualizar_kanban/`, { method: 'PATCH', body: { estado: e.target.value } });
            DA.notificar(`Pedido #${p.id} movido a "${p.estado_display}".`);
        } catch (err) {
            DA.notificar(err.message, 'danger');
        }
        cargar();
    });

    // Eliminar
    const modal = new bootstrap.Modal(document.getElementById('confirmarEliminarModal'));
    contenedor.addEventListener('click', e => {
        if (!e.target.classList.contains('btn-eliminar')) return;
        pedidoAEliminar = e.target.dataset.pedidoId;
        modal.show();
    });
    document.getElementById('btnConfirmarEliminar').addEventListener('click', async () => {
        try {
            await DA.api(`/api/pedidos/${pedidoAEliminar}/`, { method: 'DELETE' });
            DA.notificar(`Pedido #${pedidoAEliminar} eliminado.`);
        } catch (err) {
            DA.notificar(err.message, 'danger');
        }
        modal.hide();
        cargar();
    });

    document.getElementById('btnScrollLeft').addEventListener('click', () => contenedor.scrollBy({ left: -330, behavior: 'smooth' }));
    document.getElementById('btnScrollRight').addEventListener('click', () => contenedor.scrollBy({ left: 330, behavior: 'smooth' }));
    document.getElementById('btnRecargar').addEventListener('click', cargar);

    cargar();
})();
