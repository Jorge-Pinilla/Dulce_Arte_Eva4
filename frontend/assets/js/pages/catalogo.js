// Catálogo de tortas: GET/POST/PATCH/DELETE /api/productos/ con su receta BOM
(function () {
    const usuario = Layout.iniciarPagina({ roles: ['COCINERO', 'DUENO', 'ADMIN'] });
    const puedeEliminar = ['DUENO', 'ADMIN'].includes(usuario.role);

    const lista = document.getElementById('listaTortas');
    const filas = document.getElementById('filasIngredientes');
    const errorBox = document.getElementById('errorTorta');
    const modalTorta = new bootstrap.Modal(document.getElementById('tortaModal'));
    const modalEliminar = new bootstrap.Modal(document.getElementById('eliminarTortaModal'));
    let tortas = [];
    let insumos = [];
    let seleccionada = null;

    // ---------- Listado ----------
    function tarjeta(t) {
        const receta = t.ingredientes.length
            ? t.ingredientes.map(i => `
                <li class="d-flex justify-content-between">
                    <span>${DA.esc(i.insumo_nombre)}</span>
                    <span class="fw-semibold">${DA.esc(i.cantidad_necesaria)} ${DA.esc(i.unidad_medida)}</span>
                </li>`).join('')
            : '<li class="text-muted">Sin receta</li>';
        const eliminar = puedeEliminar ? `
            <button type="button" class="btn btn-sm btn-outline-danger rounded-pill" data-accion="eliminar" data-id="${t.id}"
                ${t.tiene_pedidos ? 'disabled title="Tiene pedidos asociados"' : ''}>
                <i class="bi bi-trash me-1"></i> Eliminar
            </button>` : '';
        return `
        <div class="col-md-6 col-xl-4">
            <div class="card module-card torta-card h-100 p-4 shadow-sm">
                <div class="d-flex justify-content-between align-items-start mb-2 gap-2">
                    <h5 class="fw-bold text-dark mb-0">🎂 ${DA.esc(t.nombre)}</h5>
                    <span class="precio">${DA.formatoPrecio(t.precio_base)}</span>
                </div>
                ${t.descripcion ? `<p class="text-muted small mb-3">${DA.esc(t.descripcion)}</p>` : ''}
                <div class="info-label mb-1" style="font-size:.7rem; font-weight:700; letter-spacing:.5px; color:#3c133a;">RECETA (POR TORTA)</div>
                <ul class="list-unstyled receta-lista mb-3">${receta}</ul>
                <div class="mt-auto d-flex justify-content-end gap-2 pt-2 border-top">
                    <button type="button" class="btn btn-sm btn-outline-secondary rounded-pill" data-accion="editar" data-id="${t.id}">
                        <i class="bi bi-pencil me-1"></i> Editar
                    </button>
                    ${eliminar}
                </div>
            </div>
        </div>`;
    }

    function pintar() {
        const texto = document.getElementById('buscarTorta').value.trim().toLowerCase();
        const visibles = tortas.filter(t => t.nombre.toLowerCase().includes(texto));
        lista.innerHTML = visibles.map(tarjeta).join('') ||
            '<div class="col-12 text-center py-5 text-muted">No hay tortas que coincidan.</div>';
    }

    async function cargar() {
        try {
            [tortas, insumos] = await Promise.all([DA.api('/api/productos/'), DA.api('/api/insumos/')]);
            pintarListaInsumos();
            pintar();
        } catch (err) {
            lista.innerHTML = `<div class="col-12 text-center py-5 text-danger">${DA.esc(err.message)}</div>`;
        }
    }

    // ---------- Filas de ingredientes (con buscador de insumos) ----------
    // Una sola <datalist> compartida: el navegador filtra las opciones mientras se escribe.
    const datalist = document.createElement('datalist');
    datalist.id = 'listaInsumos';
    document.getElementById('formTorta').appendChild(datalist);

    function pintarListaInsumos() {
        datalist.innerHTML = insumos.map(i =>
            `<option value="${DA.esc(i.nombre)}">stock: ${DA.esc(i.stock_actual)} ${DA.esc(i.unidad_medida)}</option>`).join('');
    }

    function buscarInsumo(texto) {
        const nombre = texto.trim().toLowerCase();
        return insumos.find(i => i.nombre.toLowerCase() === nombre) || null;
    }

    function agregarFila(insumoId = '', cantidad = '', enfocar = false) {
        const fila = document.createElement('div');
        fila.className = 'fila-ingrediente d-flex align-items-center gap-2';
        fila.innerHTML = `
            <input type="text" class="form-control form-control-sm rounded-3 inp-insumo" list="listaInsumos"
                placeholder="Escribe para buscar un insumo..." autocomplete="off" required>
            <input type="number" class="form-control form-control-sm rounded-3 inp-cantidad" style="max-width: 110px;" min="0.01" step="0.01" placeholder="Cantidad" required>
            <span class="small text-muted lbl-unidad" style="min-width: 62px;"></span>
            <button type="button" class="btn btn-sm btn-outline-danger rounded-circle btn-quitar" title="Quitar ingrediente"><i class="bi bi-x-lg"></i></button>`;
        const campo = fila.querySelector('.inp-insumo');
        const unidad = fila.querySelector('.lbl-unidad');
        const inicial = insumos.find(i => String(i.id) === String(insumoId));
        campo.value = inicial ? inicial.nombre : '';
        fila.querySelector('.inp-cantidad').value = cantidad;
        const actualizar = () => {
            const insumo = buscarInsumo(campo.value);
            unidad.textContent = insumo ? insumo.unidad_medida : '';
            campo.classList.toggle('is-invalid', campo.value.trim() !== '' && !insumo);
        };
        campo.addEventListener('input', actualizar);
        campo.addEventListener('change', actualizar);
        actualizar();
        filas.appendChild(fila);
        if (enfocar) {
            fila.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
            campo.focus();
        }
    }

    filas.addEventListener('click', e => {
        const boton = e.target.closest('.btn-quitar');
        if (boton) boton.closest('.fila-ingrediente').remove();
    });
    document.getElementById('btnAgregarIngrediente').addEventListener('click', () => agregarFila('', '', true));

    function abrirFormulario(torta = null) {
        seleccionada = torta;
        errorBox.classList.add('d-none');
        document.getElementById('formTorta').reset();
        filas.innerHTML = '';
        document.getElementById('tortaId').value = torta ? torta.id : '';
        document.getElementById('tortaModalTitulo').textContent = torta ? `✏️ Editar: ${torta.nombre}` : '✨ Nueva Torta';
        document.getElementById('avisoEdicion').classList.toggle('d-none', !torta);
        if (torta) {
            document.getElementById('tortaNombre').value = torta.nombre;
            document.getElementById('tortaPrecio').value = torta.precio_base;
            document.getElementById('tortaDescripcion').value = torta.descripcion || '';
            torta.ingredientes.forEach(i => agregarFila(i.insumo, i.cantidad_necesaria));
        }
        if (!filas.children.length) agregarFila();
        modalTorta.show();
    }

    document.getElementById('btnNuevaTorta').addEventListener('click', () => abrirFormulario());
    document.getElementById('buscarTorta').addEventListener('input', pintar);

    lista.addEventListener('click', e => {
        const boton = e.target.closest('button[data-accion]');
        if (!boton) return;
        const torta = tortas.find(t => String(t.id) === boton.dataset.id);
        if (boton.dataset.accion === 'editar') {
            abrirFormulario(torta);
        } else if (boton.dataset.accion === 'eliminar') {
            seleccionada = torta;
            document.getElementById('eliminarTortaTexto').textContent =
                `¿Seguro que quieres eliminar "${torta.nombre}" del catálogo? También se borrará su receta.`;
            modalEliminar.show();
        }
    });

    // ---------- Guardar (POST si es nueva, PATCH si se edita) ----------
    document.getElementById('formTorta').addEventListener('submit', async e => {
        e.preventDefault();
        errorBox.classList.add('d-none');
        const filasActuales = [...filas.querySelectorAll('.fila-ingrediente')];
        if (!filasActuales.length) {
            errorBox.textContent = 'Agrega al menos un ingrediente a la receta.';
            errorBox.classList.remove('d-none');
            return;
        }
        const receta = [];
        for (const f of filasActuales) {
            const campo = f.querySelector('.inp-insumo');
            const insumo = buscarInsumo(campo.value);
            const cantidad = f.querySelector('.inp-cantidad').value;
            if (!insumo) {
                campo.classList.add('is-invalid');
                errorBox.textContent = `"${campo.value || '(vacío)'}" no es un insumo válido. Elige uno de la lista.`;
                errorBox.classList.remove('d-none');
                campo.focus();
                return;
            }
            if (!(Number(cantidad) > 0)) {
                errorBox.textContent = `Ingresa una cantidad mayor a 0 para "${insumo.nombre}".`;
                errorBox.classList.remove('d-none');
                f.querySelector('.inp-cantidad').focus();
                return;
            }
            receta.push({ insumo: insumo.id, cantidad_necesaria: cantidad });
        }
        const cuerpo = {
            nombre: document.getElementById('tortaNombre').value.trim(),
            precio_base: Number(document.getElementById('tortaPrecio').value),
            descripcion: document.getElementById('tortaDescripcion').value.trim(),
            receta,
        };
        const id = document.getElementById('tortaId').value;
        const boton = document.getElementById('btnGuardarTorta');
        boton.disabled = true;
        try {
            const torta = id
                ? await DA.api(`/api/productos/${id}/`, { method: 'PATCH', body: cuerpo })
                : await DA.api('/api/productos/', { method: 'POST', body: cuerpo });
            DA.notificar(id ? `"${torta.nombre}" actualizada.` : `"${torta.nombre}" agregada al catálogo.`);
            modalTorta.hide();
            cargar();
        } catch (err) {
            errorBox.textContent = err.message;
            errorBox.classList.remove('d-none');
        } finally {
            boton.disabled = false;
        }
    });

    document.getElementById('btnEliminarTorta').addEventListener('click', async () => {
        try {
            await DA.api(`/api/productos/${seleccionada.id}/`, { method: 'DELETE' });
            DA.notificar(`"${seleccionada.nombre}" eliminada del catálogo.`);
        } catch (err) {
            DA.notificar(err.message, 'danger');
        }
        modalEliminar.hide();
        cargar();
    });

    cargar();
})();