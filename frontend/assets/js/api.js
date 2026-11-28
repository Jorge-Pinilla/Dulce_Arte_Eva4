/*
 * Cliente HTTP de Dulce Arte: todas las llamadas a la API pasan por aquí.
 *  - Envía y recibe JSON.
 *  - Agrega el header Authorization: Bearer <access JWT>.
 *  - Si el access token expiró (401), usa el refresh token una vez y reintenta.
 *  - Traduce errores de DRF (400/403/409/429) a mensajes legibles.
 *
 * Los tokens se guardan en sessionStorage: se borran al cerrar la pestaña y no
 * viajan automáticamente en cada petición (no hay riesgo de CSRF). El riesgo es
 * XSS, por eso todo texto que viene de la API se escapa con esc() antes de
 * insertarlo en el HTML y el servidor envía una Content-Security-Policy.
 */
(function () {
    const API = (window.DULCEARTE_CONFIG.API_BASE_URL || '').replace(/\/$/, '');
    const K_ACCESS = 'da_access', K_REFRESH = 'da_refresh', K_USUARIO = 'da_usuario';

    const Sesion = {
        guardar(data) {
            if (data.access) sessionStorage.setItem(K_ACCESS, data.access);
            if (data.refresh) sessionStorage.setItem(K_REFRESH, data.refresh);
            if (data.usuario) sessionStorage.setItem(K_USUARIO, JSON.stringify(data.usuario));
        },
        access: () => sessionStorage.getItem(K_ACCESS),
        refresh: () => sessionStorage.getItem(K_REFRESH),
        usuario() {
            try { return JSON.parse(sessionStorage.getItem(K_USUARIO)); } catch (e) { return null; }
        },
        limpiar() { [K_ACCESS, K_REFRESH, K_USUARIO].forEach(k => sessionStorage.removeItem(k)); },
    };

    class ApiError extends Error {
        constructor(mensaje, status, data) { super(mensaje); this.status = status; this.data = data; }
    }

    function mensajeDeError(data, status) {
        if (status === 429) return 'Demasiadas solicitudes: se alcanzó el límite (rate limit). Espera unos segundos.';
        if (!data) return `Error ${status}`;
        if (typeof data === 'string') return data;
        if (data.error) return data.error;
        if (data.detail) return data.detail;
        if (data.message) return data.message;          // respuesta propia de API Gateway
        const partes = [];
        for (const [campo, valor] of Object.entries(data)) {
            if (campo === 'faltantes') continue;
            const texto = Array.isArray(valor) ? valor.join(' ') : (typeof valor === 'object' ? JSON.stringify(valor) : valor);
            partes.push(campo === 'non_field_errors' ? texto : `${campo}: ${texto}`);
        }
        return partes.join(' | ') || `Error ${status}`;
    }

    let refrescando = null;
    async function refrescarToken() {
        if (!Sesion.refresh()) return false;
        refrescando = refrescando || fetch(`${API}/api/token/refresh/`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ refresh: Sesion.refresh() }),
        }).then(async r => {
            if (!r.ok) return false;
            Sesion.guardar(await r.json());   // ROTATE_REFRESH_TOKENS entrega un refresh nuevo
            return true;
        }).catch(() => false).finally(() => { refrescando = null; });
        return refrescando;
    }

    async function api(ruta, { method = 'GET', body, form, auth = true, reintento = true } = {}) {
        const headers = { 'Accept': 'application/json' };
        const opciones = { method, headers };
        if (form) {
            opciones.body = form;                         // multipart (fotos)
        } else if (body !== undefined) {
            headers['Content-Type'] = 'application/json';
            opciones.body = JSON.stringify(body);
        }
        if (auth && Sesion.access()) headers['Authorization'] = `Bearer ${Sesion.access()}`;

        let resp;
        try {
            resp = await fetch(`${API}${ruta}`, opciones);
        } catch (e) {
            throw new ApiError('No se pudo conectar con la API. Revisa API_BASE_URL y CORS.', 0);
        }

        if (resp.status === 401 && auth && reintento) {
            if (await refrescarToken()) return api(ruta, { method, body, form, auth, reintento: false });
            Sesion.limpiar();
            window.location.href = 'index.html?expirada=1';
            throw new ApiError('Sesión expirada', 401);
        }

        const texto = await resp.text();
        let data = null;
        try { data = texto ? JSON.parse(texto) : null; } catch (e) { data = texto; }
        if (!resp.ok) throw new ApiError(mensajeDeError(data, resp.status), resp.status, data);
        return data;
    }

    function esc(valor) {
        return String(valor ?? '').replace(/[&<>"']/g, c => ({
            '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
        }[c]));
    }

    function formatoFecha(iso) {
        if (!iso) return '';
        const d = new Date(iso);
        const p = n => String(n).padStart(2, '0');
        return `${p(d.getDate())}/${p(d.getMonth() + 1)} ${p(d.getHours())}:${p(d.getMinutes())}`;
    }

    function formatoPrecio(n) {
        return '$' + Number(n).toLocaleString('es-CL');
    }

    function notificar(mensaje, tipo = 'success') {
        let zona = document.getElementById('zonaAvisos');
        if (!zona) {
            zona = document.createElement('div');
            zona.id = 'zonaAvisos';
            document.body.appendChild(zona);
        }
        const div = document.createElement('div');
        div.className = `alert alert-${tipo} alert-dismissible fade show shadow rounded-4`;
        div.setAttribute('role', 'alert');
        div.textContent = mensaje;
        const cerrar = document.createElement('button');
        cerrar.type = 'button';
        cerrar.className = 'btn-close';
        cerrar.setAttribute('data-bs-dismiss', 'alert');
        div.appendChild(cerrar);
        zona.appendChild(div);
        setTimeout(() => div.remove(), 6000);
    }

    window.DA = { api, Sesion, ApiError, esc, formatoFecha, formatoPrecio, notificar, refrescarToken };
})();
