/*
 * Navbar y footer comunes (mismo diseño que templates/base.html de la Eva 3).
 * iniciarPagina() protege cada página: sin token -> login; rol no permitido -> inicio.
 * Ojo: esto es solo experiencia de usuario. La protección real la hace la API
 * (JWT + PermisoPorRol), que responde 401/403 aunque alguien manipule el JS.
 */
(function () {
    const ROLES = {
        ADMIN: 'Administrador',
        DUENO: 'Dueño / Administración',
        VENDEDOR: 'Vendedor',
        COCINERO: 'Cocinero / Taller',
        REPARTIDOR: 'Repartidor / Despachos',
    };
    const MENU = [
        { href: 'dashboard.html', icono: 'bi-house-door-fill', texto: 'Inicio', roles: Object.keys(ROLES) },
        { href: 'kanban.html', icono: 'bi-kanban-fill', texto: 'Kanban', roles: ['VENDEDOR', 'COCINERO', 'DUENO', 'ADMIN'] },
        { href: 'nuevo-pedido.html', icono: 'bi-plus-circle-fill', texto: 'Nuevo Pedido', roles: ['VENDEDOR', 'DUENO', 'ADMIN'] },
        { href: 'catalogo.html', icono: 'bi-cake2-fill', texto: 'Catálogo', roles: ['COCINERO', 'DUENO', 'ADMIN'] },
        { href: 'inventario.html', icono: 'bi-box-seam-fill', texto: 'Inventario (BOM)', roles: ['COCINERO', 'DUENO', 'ADMIN'] },
        { href: 'despachos.html', icono: 'bi-truck-front-fill', texto: 'Despachos', roles: ['REPARTIDOR', 'DUENO', 'ADMIN'] },
        { href: 'usuarios.html', icono: 'bi-people-fill', texto: 'Usuarios', roles: ['ADMIN'] },
    ];

    function puede(rol, roles) { return roles.includes(rol); }

    function renderHeader(usuario) {
        const actual = location.pathname.split('/').pop() || 'dashboard.html';
        const links = MENU.filter(m => puede(usuario.role, m.roles)).map(m => `
            <li class="nav-item">
                <a class="nav-link ${actual === m.href ? 'active' : ''}" href="${m.href}">
                    <i class="bi ${m.icono}"></i> ${m.texto}
                </a>
            </li>`).join('');

        const api = (window.DULCEARTE_CONFIG.API_BASE_URL || '').replace(/\/$/, '');
        const gestion = puede(usuario.role, ['ADMIN', 'DUENO']) ? `
            <div class="d-flex flex-column gap-1 align-items-center me-2">
                <a class="btn btn-swagger shadow-sm d-flex align-items-center gap-1" href="${api}/api/docs/" target="_blank" rel="noopener" title="Documentación interactiva de la API">
                    <i class="bi bi-lightning-charge-fill text-warning"></i> API
                </a>
            </div>` : '';

        const header = document.createElement('header');
        header.className = 'navbar-floating-container sticky-top';
        header.innerHTML = `
        <nav class="navbar navbar-expand-xl navbar-light navbar-modern container-fluid">
            <a class="d-flex align-items-center gap-3 text-decoration-none me-4" href="dashboard.html">
                <span class="logo-cursivo">Dulce Arte</span>
                <span class="brand-subtitle border-start ps-3 d-none d-sm-inline">SABOR Y ARMONÍA</span>
            </a>
            <button class="navbar-toggler border-0 shadow-none" type="button" data-bs-toggle="collapse" data-bs-target="#navbarDulceContent">
                <span class="navbar-toggler-icon"></span>
            </button>
            <div class="collapse navbar-collapse justify-content-between mt-3 mt-xl-0" id="navbarDulceContent">
                <div class="nav-pill-wrapper mx-auto my-2 my-xl-0">
                    <ul class="navbar-nav align-items-center gap-1">${links}</ul>
                </div>
                <div class="d-flex align-items-center gap-2 justify-content-end">
                    ${gestion}
                    <div class="user-chip">
                        <i class="bi bi-person-circle fs-6" style="color: var(--brand-plum);"></i>
                        <span class="fw-bold text-dark small">${DA.esc(usuario.username)}</span>
                        <span class="role-badge">${DA.esc(ROLES[usuario.role] || usuario.role)}</span>
                    </div>
                    <button class="btn btn-logout" id="btnLogout" title="Cerrar sesión activa">
                        <i class="bi bi-box-arrow-right"></i>
                    </button>
                </div>
            </div>
        </nav>`;
        document.body.prepend(header);
        document.getElementById('btnLogout').addEventListener('click', cerrarSesion);
    }

    function renderFooter() {
        const footer = document.createElement('footer');
        footer.className = 'bg-white py-3 mt-auto border-top shadow-sm';
        footer.innerHTML = `
        <div class="container-fluid px-4">
            <div class="row align-items-center">
                <div class="col-md-6 text-center text-md-start text-muted small mb-2 mb-md-0">
                    Sistema de Trazabilidad y Pedidos | <strong style="color: var(--brand-plum);">Dulce Arte</strong> &copy; 2026
                    <span class="api-badge ms-2"><i class="bi bi-hdd-network"></i> Frontend EC2 · API vía API Gateway</span>
                </div>
                <div class="col-md-6 text-center text-md-end">
                    <span class="badge" style="background-color: #270b25; color: #e0a3d7; font-weight: 500; padding: 0.5rem 1rem; border-radius: 50rem; font-size: 0.75rem; letter-spacing: 0.3px;">
                        Desarrollado por: <strong class="text-white">Jorge Ignacio Pinilla Muñoz</strong> | Sección: <strong class="text-white">AP-N4-C2</strong> | Año: <strong class="text-white">2026</strong>
                    </span>
                </div>
            </div>
        </div>`;
        document.body.appendChild(footer);
    }

    async function cerrarSesion() {
        const refresh = DA.Sesion.refresh();
        try {
            if (refresh) await DA.api('/api/auth/logout/', { method: 'POST', body: { refresh }, reintento: false });
        } catch (e) { /* aunque falle, se borra la sesión local */ }
        DA.Sesion.limpiar();
        location.href = 'index.html';
    }

    function iniciarPagina({ roles } = {}) {
        const usuario = DA.Sesion.usuario();
        if (!DA.Sesion.access() || !usuario) {
            location.href = 'index.html';
            throw new Error('Sin sesión');
        }
        if (roles && !puede(usuario.role, roles)) {
            sessionStorage.setItem('da_aviso', 'No tienes permisos para acceder a ese módulo.');
            location.href = 'dashboard.html';
            throw new Error('Sin permiso');
        }
        renderHeader(usuario);
        renderFooter();
        const aviso = sessionStorage.getItem('da_aviso');
        if (aviso) { sessionStorage.removeItem('da_aviso'); DA.notificar(aviso, 'danger'); }
        const avisoOk = sessionStorage.getItem('da_aviso_ok');
        if (avisoOk) { sessionStorage.removeItem('da_aviso_ok'); DA.notificar(avisoOk, 'success'); }
        return usuario;
    }

    window.Layout = { iniciarPagina, ROLES, puede, cerrarSesion };
})();
