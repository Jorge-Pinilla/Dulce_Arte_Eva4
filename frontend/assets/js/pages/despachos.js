// Despachos: GET /api/despachos/, PATCH /confirmar_entrega/ (foto multipart o firma base64), POST asignación
(function () {
    const usuario = Layout.iniciarPagina({ roles: ['REPARTIDOR', 'DUENO', 'ADMIN'] });
    const esGestion = ['DUENO', 'ADMIN'].includes(usuario.role);

    const lista = document.getElementById('listaDespachos');
    const entregados = document.getElementById('listaEntregados');
    const modalEl = document.getElementById('completarDespachoModal');
    const modal = new bootstrap.Modal(modalEl);
    let despachoActual = null;

    async function cargar() {
        try {
            const activos = await DA.api('/api/despachos/?confirmacion_firma=false&pedido__estado=LISTO');
            lista.innerHTML = activos.map(d => `
                <div class="col-12 col-md-6 col-xl-4">
                    <div class="despacho-card h-100 d-flex flex-column">
                        <div class="despacho-header d-flex justify-content-between align-items-center">
                            <span class="badge bg-white text-dark border border-secondary-subtle px-2 py-1 shadow-sm">Pedido #${d.pedido}</span>
                            <span class="text-muted fw-semibold small"><i class="bi bi-calendar3 me-1"></i>${DA.formatoFecha(d.pedido_info.fecha_entrega)}</span>
                        </div>
                        <div class="card-body p-4 d-flex flex-column">
                            <h5 class="fw-bold text-dark mb-1">${DA.esc(d.pedido_info.producto_nombre)}</h5>
                            <p class="text-muted small mb-3"><i class="bi bi-person-circle me-1"></i> Cliente: <strong class="text-dark">${DA.esc(d.pedido_info.nombre_cliente || '—')}</strong></p>
                            <div class="address-box mb-3">
                                <div class="info-label">Dirección de Entrega</div>
                                <div class="fw-semibold text-dark fs-6"><i class="bi bi-geo-alt-fill text-danger me-1"></i> ${DA.esc(d.direccion_entrega)}</div>
                            </div>
                            ${d.pedido_info.detalles_diseno ? `
                            <div class="mb-4">
                                <div class="info-label">Notas del Cliente</div>
                                <p class="small text-secondary mb-0 fst-italic">"${DA.esc(d.pedido_info.detalles_diseno)}"</p>
                            </div>` : ''}
                            <div class="mt-auto d-flex justify-content-between align-items-center pt-3 border-top border-light-subtle">
                                <span class="badge rounded-pill bg-warning text-dark fw-bold px-3 py-2">
                                    <i class="bi bi-truck me-1"></i> ${d.repartidor_nombre ? DA.esc(d.repartidor_nombre) : 'En Ruta'}
                                </span>
                                <button type="button" class="btn btn-primary rounded-pill px-4 fw-semibold" data-despacho-id="${d.id}" data-pedido-id="${d.pedido}">
                                    <i class="bi bi-check-circle me-1"></i> Completar
                                </button>
                            </div>
                        </div>
                    </div>
                </div>`).join('') || `
                <div class="col-12 text-center py-5">
                    <i class="bi bi-box2-heart text-muted" style="font-size: 3rem;"></i>
                    <h5 class="text-muted mt-3 fw-semibold">No hay despachos pendientes en ruta</h5>
                </div>`;

            const hechos = (await DA.api('/api/despachos/?confirmacion_firma=true&ordering=-entregado_en')).slice(0, 6);
            entregados.innerHTML = hechos.map(d => {
                const img = d.foto_comprobante || d.firma_cliente;
                return `
                <div class="col-6 col-md-4 col-xl-2">
                    <div class="despacho-card p-2 h-100">
                        ${img ? `<img class="evidencia-img" src="${DA.esc(img)}" alt="Comprobante pedido ${d.pedido}">` : '<div class="evidencia-img"></div>'}
                        <div class="small fw-semibold mt-2">Pedido #${d.pedido}</div>
                        <div class="text-muted" style="font-size:.72rem;">${d.foto_comprobante ? 'Foto' : 'Firma'} · ${DA.formatoFecha(d.entregado_en)}</div>
                    </div>
                </div>`;
            }).join('') || '<p class="text-muted small">Aún no hay entregas confirmadas.</p>';
        } catch (err) {
            DA.notificar(err.message, 'danger');
        }
    }

    // --- Firma digital en canvas (misma lógica que templates/despachos.html) ---
    const canvas = document.getElementById('firmaCanvas');
    const ctx = canvas.getContext('2d');
    let dibujando = false, hayFirma = false;

    function ajustarCanvas() {
        canvas.width = canvas.parentElement.getBoundingClientRect().width;
        ctx.lineWidth = 3; ctx.lineCap = 'round'; ctx.strokeStyle = '#3c133a';
    }
    function limpiar() { ctx.clearRect(0, 0, canvas.width, canvas.height); hayFirma = false; }
    function punto(e) {
        const r = canvas.getBoundingClientRect();
        const src = e.touches ? e.touches[0] : e;
        return [src.clientX - r.left, src.clientY - r.top];
    }
    function empezar(e) { dibujando = true; hayFirma = true; dibujar(e); }
    function terminar() { dibujando = false; ctx.beginPath(); }
    function dibujar(e) {
        if (!dibujando) return;
        e.preventDefault();
        const [x, y] = punto(e);
        ctx.lineTo(x, y); ctx.stroke(); ctx.beginPath(); ctx.moveTo(x, y);
    }
    canvas.addEventListener('mousedown', empezar);
    canvas.addEventListener('mousemove', dibujar);
    canvas.addEventListener('mouseup', terminar);
    canvas.addEventListener('mouseout', terminar);
    canvas.addEventListener('touchstart', empezar, { passive: false });
    canvas.addEventListener('touchmove', dibujar, { passive: false });
    canvas.addEventListener('touchend', terminar);
    document.getElementById('btnLimpiarFirma').addEventListener('click', limpiar);
    modalEl.addEventListener('shown.bs.modal', ajustarCanvas);
    window.addEventListener('resize', ajustarCanvas);

    lista.addEventListener('click', e => {
        const b = e.target.closest('button[data-despacho-id]');
        if (!b) return;
        despachoActual = b.dataset.despachoId;
        document.getElementById('modalPedidoId').textContent = `(Pedido #${b.dataset.pedidoId})`;
        document.getElementById('fotoComprobante').value = '';
        limpiar();
        modal.show();
    });

    document.getElementById('formCompletarDespacho').addEventListener('submit', async e => {
        e.preventDefault();
        const foto = document.getElementById('fotoComprobante').files[0];
        const boton = document.getElementById('btnProcesarEntrega');
        boton.disabled = true;
        try {
            let resp;
            const url = `/api/despachos/${despachoActual}/confirmar_entrega/`;
            if (foto) {
                const form = new FormData();                  // multipart/form-data
                form.append('foto_comprobante', foto);
                if (hayFirma) form.append('firma_base64', canvas.toDataURL('image/png'));
                resp = await DA.api(url, { method: 'PATCH', form });
            } else if (hayFirma) {
                resp = await DA.api(url, { method: 'PATCH', body: { firma_base64: canvas.toDataURL('image/png') } });
            } else {
                throw new Error('Debes capturar la firma del cliente o adjuntar una foto.');
            }
            DA.notificar(resp.mensaje);
            modal.hide();
            cargar();
        } catch (err) {
            DA.notificar(err.message, 'danger');
        } finally {
            boton.disabled = false;
        }
    });

    // --- Asignación manual (solo Dueño / Admin) ---
    if (esGestion) {
        document.getElementById('btnAsignar').classList.remove('d-none');
        document.getElementById('asignarDespachoModal').addEventListener('show.bs.modal', async () => {
            const selPedido = document.getElementById('asignarPedido');
            const selRep = document.getElementById('asignarRepartidor');
            try {
                const [pedidos, repartidores] = await Promise.all([
                    DA.api('/api/pedidos/?estado=LISTO'),
                    DA.api('/api/usuarios/?role=REPARTIDOR'),
                ]);
                const sinRuta = pedidos.filter(p => !p.despacho_id);
                selPedido.innerHTML = '<option value="">Seleccione un pedido...</option>' + sinRuta.map(p =>
                    `<option value="${p.id}">#${p.id} - ${DA.esc(p.producto_nombre)} (${DA.formatoFecha(p.fecha_entrega)})</option>`).join('');
                selRep.innerHTML = '<option value="">Sin asignar</option>' + repartidores.map(u =>
                    `<option value="${u.id}">${DA.esc(u.username)}</option>`).join('');
            } catch (err) {
                DA.notificar(err.message, 'danger');
            }
        });
        document.getElementById('formAsignar').addEventListener('submit', async e => {
            e.preventDefault();
            try {
                await DA.api('/api/despachos/', {
                    method: 'POST',
                    body: {
                        pedido: Number(document.getElementById('asignarPedido').value),
                        repartidor: document.getElementById('asignarRepartidor').value || null,
                        direccion_entrega: document.getElementById('asignarDireccion').value.trim(),
                    },
                });
                DA.notificar('Despacho asignado a ruta.');
                bootstrap.Modal.getInstance(document.getElementById('asignarDespachoModal')).hide();
                cargar();
            } catch (err) {
                DA.notificar(err.message, 'danger');
            }
        });
    }

    cargar();
})();
