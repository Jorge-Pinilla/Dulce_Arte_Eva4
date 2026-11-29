// Mantenedor de usuarios (solo ADMIN): GET, POST, PATCH y DELETE /api/usuarios/
(function () {
    const yo = Layout.iniciarPagina({ roles: ['ADMIN'] });

    const tabla = document.getElementById('tablaUsuarios');
    const errorBox = document.getElementById('errorUsuario');
    const modalUsuario = new bootstrap.Modal(document.getElementById('usuarioModal'));
    const modalEliminar = new bootstrap.Modal(document.getElementById('eliminarUsuarioModal'));
    const COLOR_ROL = {
        ADMIN: 'background-color:#3c133a;color:#fff;',
        DUENO: 'background-color:#d81b60;color:#fff;',
        VENDEDOR: 'background-color:#fde3ef;color:#3c133a;',
        COCINERO: 'background-color:#fff1d6;color:#6b4a00;',
        REPARTIDOR: 'background-color:#e2f0ff;color:#0b3d6b;',
    };
    let usuarios = [];
    let seleccionado = null;

    function fecha(iso) {
        return iso ? new Date(iso).toLocaleString('es-CL', { dateStyle: 'short', timeStyle: 'short' }) : 'Nunca';
    }

    function pintar() {
        const texto = document.getElementById('buscarUsuario').value.trim().toLowerCase();
        const rol = document.getElementById('filtroRol').value;
        const visibles = usuarios.filter(u =>
            (!rol || u.role === rol) &&
            [u.username, u.email, u.first_name, u.last_name].join(' ').toLowerCase().includes(texto));

        tabla.innerHTML = visibles.map(u => {
            const esYo = u.id === yo.id;
            return `
            <tr class="${u.is_active ? '' : 'opacity-50'}">
                <td class="fw-bold text-dark py-3 px-4">
                    <i class="bi bi-person-circle me-1" style="color:#3c133a;"></i> ${DA.esc(u.username)}
                    ${esYo ? '<span class="badge bg-secondary-subtle text-secondary ms-1">Tú</span>' : ''}
                </td>
                <td>${DA.esc([u.first_name, u.last_name].filter(Boolean).join(' ') || '—')}</td>
                <td class="text-muted small">${DA.esc(u.email || '—')}</td>
                <td><span class="badge rounded-pill px-3 py-2" style="${COLOR_ROL[u.role] || ''}">${DA.esc(u.role_display)}</span></td>
                <td>${u.is_active
                    ? '<span class="badge bg-success rounded-pill px-3 py-2">Activo</span>'
                    : '<span class="badge bg-secondary rounded-pill px-3 py-2">Inactivo</span>'}</td>
                <td class="text-muted small">${fecha(u.last_login)}</td>
                <td class="text-end px-4">
                    <button type="button" class="btn btn-sm btn-outline-secondary rounded-pill me-1" data-accion="editar" data-id="${u.id}">
                        <i class="bi bi-pencil me-1"></i> Editar
                    </button>
                    <button type="button" class="btn btn-sm btn-outline-danger rounded-pill" data-accion="eliminar" data-id="${u.id}"
                        ${esYo || u.es_superusuario ? 'disabled title="No se puede eliminar esta cuenta desde aquí"' : ''}>
                        <i class="bi bi-trash me-1"></i> Eliminar
                    </button>
                </td>
            </tr>`;
        }).join('') || '<tr><td colspan="7" class="text-center py-4 text-muted">No hay usuarios que coincidan.</td></tr>';
    }

    async function cargar() {
        try {
            usuarios = await DA.api('/api/usuarios/');
            pintar();
        } catch (err) {
            tabla.innerHTML = `<tr><td colspan="7" class="text-center py-4 text-danger">${DA.esc(err.message)}</td></tr>`;
        }
    }

    function abrirFormulario(u = null) {
        seleccionado = u;
        errorBox.classList.add('d-none');
        document.getElementById('formUsuario').reset();
        document.getElementById('usuarioId').value = u ? u.id : '';
        document.getElementById('usuarioModalTitulo').textContent = u ? `✏️ Editar: ${u.username}` : '✨ Nuevo Usuario';
        document.getElementById('usuarioUsername').value = u ? u.username : '';
        document.getElementById('usuarioEmail').value = u ? u.email : '';
        document.getElementById('usuarioNombre').value = u ? u.first_name : '';
        document.getElementById('usuarioApellido').value = u ? u.last_name : '';
        document.getElementById('usuarioRol').value = u ? u.role : 'VENDEDOR';
        document.getElementById('usuarioActivo').checked = u ? u.is_active : true;
        document.getElementById('usuarioPassword').placeholder = u ? 'Dejar en blanco para no cambiarla' : 'Contraseña inicial';
        document.getElementById('ayudaPassword').textContent = u
            ? 'Solo escribe una contraseña si quieres reemplazar la actual.'
            : 'Mínimo 8 caracteres, no solo números ni una clave común.';
        modalUsuario.show();
    }

    document.getElementById('btnNuevoUsuario').addEventListener('click', () => abrirFormulario());
    document.getElementById('buscarUsuario').addEventListener('input', pintar);
    document.getElementById('filtroRol').addEventListener('change', pintar);

    tabla.addEventListener('click', e => {
        const boton = e.target.closest('button[data-accion]');
        if (!boton) return;
        const u = usuarios.find(x => String(x.id) === boton.dataset.id);
        if (boton.dataset.accion === 'editar') {
            abrirFormulario(u);
        } else {
            seleccionado = u;
            document.getElementById('eliminarUsuarioTexto').textContent =
                `¿Seguro que quieres eliminar la cuenta "${u.username}"? Esta acción no se puede deshacer. ` +
                'Si el usuario tiene pedidos registrados, desactívalo en lugar de eliminarlo.';
            modalEliminar.show();
        }
    });

    document.getElementById('formUsuario').addEventListener('submit', async e => {
        e.preventDefault();
        errorBox.classList.add('d-none');
        const id = document.getElementById('usuarioId').value;
        const password = document.getElementById('usuarioPassword').value;
        const cuerpo = {
            username: document.getElementById('usuarioUsername').value.trim(),
            email: document.getElementById('usuarioEmail').value.trim(),
            first_name: document.getElementById('usuarioNombre').value.trim(),
            last_name: document.getElementById('usuarioApellido').value.trim(),
            role: document.getElementById('usuarioRol').value,
            is_active: document.getElementById('usuarioActivo').checked,
        };
        if (password) cuerpo.password = password;
        if (!id && !password) {
            errorBox.textContent = 'La contraseña es obligatoria al crear un usuario.';
            errorBox.classList.remove('d-none');
            return;
        }
        const boton = document.getElementById('btnGuardarUsuario');
        boton.disabled = true;
        try {
            const u = id
                ? await DA.api(`/api/usuarios/${id}/`, { method: 'PATCH', body: cuerpo })
                : await DA.api('/api/usuarios/', { method: 'POST', body: cuerpo });
            DA.notificar(id ? `Usuario "${u.username}" actualizado.` : `Usuario "${u.username}" creado como ${u.role_display}.`);
            modalUsuario.hide();
            cargar();
        } catch (err) {
            errorBox.textContent = err.message;
            errorBox.classList.remove('d-none');
        } finally {
            boton.disabled = false;
        }
    });

    document.getElementById('btnEliminarUsuario').addEventListener('click', async () => {
        try {
            await DA.api(`/api/usuarios/${seleccionado.id}/`, { method: 'DELETE' });
            DA.notificar(`Usuario "${seleccionado.username}" eliminado.`);
        } catch (err) {
            DA.notificar(err.message, 'danger');
        }
        modalEliminar.hide();
        cargar();
    });

    cargar();
})();