// Nuevo pedido: GET /api/productos/ y POST /api/pedidos/ (descuenta BOM y crea el despacho)
(async function () {
    Layout.iniciarPagina({ roles: ['VENDEDOR', 'DUENO', 'ADMIN'] });

    const btn = document.getElementById('dropdownBtn');
    const menu = document.getElementById('dropdownMenu');
    const lista = document.getElementById('listaProductos');
    const hidden = document.getElementById('productoId');
    const etiqueta = document.getElementById('selectedLabel');
    const receta = document.getElementById('recetaProducto');
    const errorBox = document.getElementById('errorPedido');
    let productos = [];

    // La fecha mínima es "ahora" (la API también lo valida)
    const ahora = new Date(Date.now() - new Date().getTimezoneOffset() * 60000);
    document.getElementById('fechaEntrega').min = ahora.toISOString().slice(0, 16);

    try {
        productos = await DA.api('/api/productos/');
        lista.innerHTML = productos.map(p => `
            <button type="button" class="list-group-item list-group-item-action py-3 px-3 border-bottom d-flex justify-content-between align-items-center option-item" data-id="${p.id}">
                <span class="fw-medium text-dark">🎂 ${DA.esc(p.nombre)}</span>
                <span class="badge rounded-pill px-3 py-2" style="background-color: #3c133a; color: #ffffff;">${DA.formatoPrecio(p.precio_base)}</span>
            </button>`).join('') || '<div class="list-group-item text-muted small">No hay productos registrados.</div>';
    } catch (err) {
        lista.innerHTML = `<div class="list-group-item text-danger small">${DA.esc(err.message)}</div>`;
    }

    btn.addEventListener('click', e => { e.stopPropagation(); menu.classList.toggle('d-none'); });
    document.addEventListener('click', e => {
        if (!btn.contains(e.target) && !menu.contains(e.target)) menu.classList.add('d-none');
    });
    lista.addEventListener('click', e => {
        const opcion = e.target.closest('.option-item');
        if (!opcion) return;
        const producto = productos.find(p => String(p.id) === opcion.dataset.id);
        hidden.value = producto.id;
        etiqueta.textContent = `${producto.nombre} — ${DA.formatoPrecio(producto.precio_base)}`;
        etiqueta.classList.remove('text-muted');
        etiqueta.classList.add('text-dark', 'fw-bold');
        menu.classList.add('d-none');
        // Muestra la receta (BOM) que se descontará del inventario
        if (producto.ingredientes && producto.ingredientes.length) {
            receta.innerHTML = '<i class="bi bi-box-seam"></i> Se descontará del inventario: ' +
                producto.ingredientes.map(i => `${DA.esc(i.cantidad_necesaria)} ${DA.esc(i.unidad_medida)} de ${DA.esc(i.insumo_nombre)}`).join(', ');
            receta.classList.remove('d-none');
        } else {
            receta.classList.add('d-none');
        }
    });

    document.getElementById('formPedido').addEventListener('submit', async e => {
        e.preventDefault();
        errorBox.classList.add('d-none');
        const form = e.target;
        if (!hidden.value) {
            errorBox.textContent = 'Selecciona un pastel de la carta.';
            errorBox.classList.remove('d-none');
            return;
        }
        const fechaLocal = document.getElementById('fechaEntrega').value;
        const cuerpo = {
            producto: Number(hidden.value),
            nombre_cliente: document.getElementById('nombreCliente').value.trim(),
            direccion_entrega: document.getElementById('direccionEntrega').value.trim(),
            detalles_diseno: document.getElementById('detallesDiseno').value.trim(),
            fecha_entrega: fechaLocal ? new Date(fechaLocal).toISOString() : '',
        };
        form.classList.add('cargando');
        try {
            const pedido = await DA.api('/api/pedidos/', { method: 'POST', body: cuerpo });
            sessionStorage.setItem('da_aviso_ok', `Pedido #${pedido.id} registrado. Insumos descontados y ruta generada.`);
            location.href = 'kanban.html';
        } catch (err) {
            errorBox.textContent = err.message;
            errorBox.classList.remove('d-none');
        } finally {
            form.classList.remove('cargando');
        }
    });
})();
