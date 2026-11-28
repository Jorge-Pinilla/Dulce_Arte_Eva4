// Login y registro contra la API (JWT)
(function () {
    if (DA.Sesion.access() && DA.Sesion.usuario()) {
        location.href = 'dashboard.html';
        return;
    }

    const cardLogin = document.getElementById('cardLogin');
    const cardRegistro = document.getElementById('cardRegistro');
    const errorLogin = document.getElementById('errorLogin');
    const errorRegistro = document.getElementById('errorRegistro');

    function mostrarError(el, texto) { el.textContent = texto; el.classList.remove('d-none'); }

    if (new URLSearchParams(location.search).get('expirada')) {
        mostrarError(errorLogin, 'Tu sesión expiró. Vuelve a iniciar sesión.');
    }

    document.getElementById('irRegistro').addEventListener('click', e => {
        e.preventDefault(); cardLogin.classList.add('d-none'); cardRegistro.classList.remove('d-none');
    });
    document.getElementById('irLogin').addEventListener('click', e => {
        e.preventDefault(); cardRegistro.classList.add('d-none'); cardLogin.classList.remove('d-none');
    });

    async function iniciarSesion(username, password) {
        // POST /api/token/ -> { access, refresh, usuario: {username, role, ...} }
        const data = await DA.api('/api/token/', { method: 'POST', body: { username, password }, auth: false });
        DA.Sesion.guardar(data);
        location.href = 'dashboard.html';
    }

    document.getElementById('formLogin').addEventListener('submit', async e => {
        e.preventDefault();
        errorLogin.classList.add('d-none');
        const form = e.target;
        form.classList.add('cargando');
        try {
            await iniciarSesion(
                document.getElementById('loginUsuario').value.trim(),
                document.getElementById('loginPassword').value,
            );
        } catch (err) {
            mostrarError(errorLogin, err.status === 401
                ? 'Usuario o contraseña incorrectos. Por favor, intenta de nuevo.'
                : err.message);
        } finally {
            form.classList.remove('cargando');
        }
    });

    document.getElementById('formRegistro').addEventListener('submit', async e => {
        e.preventDefault();
        errorRegistro.classList.add('d-none');
        const form = e.target;
        const username = document.getElementById('regUsuario').value.trim();
        const password = document.getElementById('regPassword').value;
        form.classList.add('cargando');
        try {
            await DA.api('/api/auth/registro/', {
                method: 'POST', auth: false,
                body: {
                    username,
                    email: document.getElementById('regEmail').value.trim(),
                    role: document.getElementById('regRol').value,
                    password,
                },
            });
            await iniciarSesion(username, password);
        } catch (err) {
            mostrarError(errorRegistro, err.message);
        } finally {
            form.classList.remove('cargando');
        }
    });
})();
