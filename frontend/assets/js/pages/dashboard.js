// Inicio: hero, indicadores en vivo y módulos según el rol
(async function () {
    const usuario = Layout.iniciarPagina();
    const rol = usuario.role;
    const puede = roles => Layout.puede(rol, roles);

    // Botones del hero
    const acciones = [];
    if (puede(['VENDEDOR', 'COCINERO', 'DUENO', 'ADMIN'])) {
        acciones.push('<a href="kanban.html" class="btn btn-hero-primary shadow-sm"><i class="bi bi-kanban me-2"></i>Ver Tablero Kanban</a>');
    }
    if (puede(['VENDEDOR', 'DUENO', 'ADMIN'])) {
        acciones.push('<a href="nuevo-pedido.html" class="btn btn-hero-outline"><i class="bi bi-plus-lg me-2"></i>Nuevo Pedido</a>');
    }
    if (rol === 'REPARTIDOR') {
        acciones.push('<a href="despachos.html" class="btn btn-hero-primary shadow-sm"><i class="bi bi-truck me-2"></i>Mis Rutas</a>');
    }
    document.getElementById('accionesHero').innerHTML = acciones.join('');

    // Módulos (mismas tarjetas que templates/dashboard.html, filtradas por rol)
    const modulos = [
        { href: 'kanban.html', icono: 'bi-layout-three-columns', titulo: 'Tablero Kanban',
          texto: 'Controla el avance de los pasteles en las distintas estaciones de cocina (Recibido, Preparación, Horneado, Calidad).',
          roles: ['VENDEDOR', 'COCINERO', 'DUENO', 'ADMIN'] },
        { href: 'catalogo.html', icono: 'bi-cake2-fill', titulo: 'Catálogo de Tortas',
          texto: 'Agrega nuevas tortas a la carta con su precio y su receta: los ingredientes del inventario que gasta cada una.',
          roles: ['COCINERO', 'DUENO', 'ADMIN'] },
        { href: 'inventario.html', icono: 'bi-box-seam-fill', titulo: 'Inventario & BOM',
          texto: 'Visualiza el stock de insumos en bodega en tiempo real y gestiona niveles críticos tras el descuento de cada pedido.',
          roles: ['COCINERO', 'DUENO', 'ADMIN'] },
        { href: 'despachos.html', icono: 'bi-truck-front-fill', titulo: 'Rutas de Despacho',
          texto: 'Módulo para repartidores con carga de comprobantes fotográficos, firmas digitales y gestión de entregas listos.',
          roles: ['REPARTIDOR', 'DUENO', 'ADMIN'] },
        { href: 'usuarios.html', icono: 'bi-people-fill', titulo: 'Usuarios',
          texto: 'Crea cuentas para el personal, asigna roles (incluido otros administradores), desactiva o elimina usuarios.',
          roles: ['ADMIN'] },
    ];
    const visibles = modulos.filter(m => puede(m.roles));
    const columna = visibles.length >= 4 ? 'col-md-6 col-xl-4' : 'col-md-4';
    document.getElementById('modulos').innerHTML = visibles.map(m => `
        <div class="${columna}">
            <a href="${m.href}" class="text-decoration-none">
                <div class="card module-card h-100 p-4 shadow-sm">
                    <div class="d-flex align-items-center justify-content-between mb-3">
                        <div class="icon-badge"><i class="bi ${m.icono}"></i></div>
                        <i class="bi bi-arrow-right text-muted fs-5"></i>
                    </div>
                    <h5 class="fw-bold text-dark mb-2">${m.titulo}</h5>
                    <p class="text-muted small mb-0" style="line-height: 1.5;">${m.texto}</p>
                </div>
            </a>
        </div>`).join('');

    // Banner desde S3 (URL prefirmada entregada por la API)
    DA.api('/api/recursos/').then(r => {
        if (r && r.banner) document.getElementById('imgBanner').src = r.banner;
    }).catch(() => { /* se mantiene la copia local */ });

    // Indicadores en vivo (cada uno solo si el rol puede leer ese recurso)
    const tarjetas = [];
    const tarjeta = (icono, valor, texto) => `
        <div class="col-md-4">
            <div class="card module-card p-4 shadow-sm d-flex flex-row align-items-center gap-3">
                <div class="icon-badge"><i class="bi ${icono}"></i></div>
                <div><div class="fs-3 fw-bold" style="color:#3c133a;">${DA.esc(valor)}</div>
                <div class="text-muted small">${texto}</div></div>
            </div>
        </div>`;
    try {
        if (puede(['VENDEDOR', 'COCINERO', 'DUENO', 'ADMIN'])) {
            const pedidos = await DA.api('/api/pedidos/');
            tarjetas.push(tarjeta('bi-receipt', pedidos.filter(p => p.estado !== 'DESPACHADO').length, 'Pedidos activos en cocina'));
        }
        if (puede(['COCINERO', 'DUENO', 'ADMIN'])) {
            const insumos = await DA.api('/api/insumos/');
            tarjetas.push(tarjeta('bi-exclamation-triangle', insumos.filter(i => i.es_critico).length, 'Insumos en nivel crítico'));
        }
        if (puede(['REPARTIDOR', 'DUENO', 'ADMIN'])) {
            const rutas = await DA.api('/api/despachos/?confirmacion_firma=false&pedido__estado=LISTO');
            tarjetas.push(tarjeta('bi-truck', rutas.length, 'Despachos listos para salir'));
        }
    } catch (err) {
        DA.notificar(err.message, 'warning');
    }
    document.getElementById('indicadores').innerHTML = tarjetas.join('');
})();
