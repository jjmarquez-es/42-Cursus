/**
 * IO_moon - Users and Invitations Management Controller
 * File: js/users.js
 */

const STORAGE_INVITES_KEY = 'io_moon_pending_invitations';

let usersList = [];
let originalUser = null;
let pendingInvitationsList = [];
let userIdToDelete = null;

let tbody;
let alertBox;
let userModal;
let usersCount;
let inputSearch;
let selectRole;
let selectStatus;

function escapeHtmlUsers(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

document.addEventListener('DOMContentLoaded', async () => {
    if (typeof verifyAccess === 'function') {
        const admin = await verifyAccess(true);
        if (!admin) return;
    }

    tbody = document.getElementById('users-table-body');
    alertBox = document.getElementById('users-alert');
    userModal = document.getElementById('modal-user');
    usersCount = document.getElementById('users-count');

    inputSearch = document.getElementById('filter-search');
    selectRole = document.getElementById('filter-role');
    selectStatus = document.getElementById('filter-status');

    if (inputSearch) inputSearch.addEventListener('input', window.applyFilters);
    if (selectRole) selectRole.addEventListener('change', window.applyFilters);
    if (selectStatus) selectStatus.addEventListener('change', window.applyFilters);

    const userForm = document.getElementById('form-user');
    const inviteForm = document.getElementById('form-invite');
    if (userForm) userForm.addEventListener('submit', saveUser);
    if (inviteForm) inviteForm.addEventListener('submit', sendUserInvitation);

    // User deletion confirmation modal events
    const btnCloseDelete = document.getElementById('btn-close-delete-user-modal');
    const btnCancelDelete = document.getElementById('btn-cancel-delete-user');
    const btnConfirmDelete = document.getElementById('btn-confirm-delete-user');

    if (btnCloseDelete) btnCloseDelete.addEventListener('click', closeDeleteUserModal);
    if (btnCancelDelete) btnCancelDelete.addEventListener('click', closeDeleteUserModal);
    if (btnConfirmDelete) btnConfirmDelete.addEventListener('click', executeUserDeletion);

    // Event delegation on users table (Edit, Activate/Suspend, Delete)
    if (tbody) {
        tbody.addEventListener('click', (e) => {
            const btn = e.target.closest('button[data-action]');
            if (!btn) return;

            const action = btn.dataset.action;
            const userId = btn.dataset.userId;
            if (!userId) return;

            if (action === 'edit') {
                window.editUser(userId);
            } else if (action === 'toggle-status') {
                const nextStatus = btn.dataset.nextActive === 'true';
                window.toggleUserStatus(userId, nextStatus, btn);
            } else if (action === 'delete') {
                const user = usersList.find(u => String(u.user_id || u.id) === String(userId));
                window.requestUserDeletion(userId, user?.full_name, user?.email);
            }
        });
    }

    // Event delegation on invitations table (Resend action only)
    const tbodyInv = document.getElementById('invitations-table-body');
    if (tbodyInv) {
        tbodyInv.addEventListener('click', (e) => {
            const btn = e.target.closest('button[data-action="resend-invite"]');
            if (!btn) return;
            window.resendInvitation(btn.dataset.id, btn.dataset.email);
        });
    }

    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
            const deleteModal = document.getElementById('modal-confirm-delete-user');
            if (deleteModal && !deleteModal.classList.contains('hidden')) {
                closeDeleteUserModal();
                return;
            }
            if (userModal && !userModal.classList.contains('hidden')) closeUserModal();
            const inviteModal = document.getElementById('modal-invite');
            if (inviteModal && !inviteModal.classList.contains('hidden')) closeInviteModal();
        }
    });

    await loadUsersFromAPI();
    await loadPendingInvitations();
});

function getAuthHeaders() {
    const token = sessionStorage.getItem('access_token');
    return {
        'Accept': 'application/json',
        'Content-Type': 'application/json',
        ...(token ? { 'Authorization': `Bearer ${token}` } : {})
    };
}

function getCurrentUserId() {
    try {
        const raw = sessionStorage.getItem('user');
        if (!raw) return null;
        const parsed = JSON.parse(raw);
        const u = parsed.user || parsed;
        return String(u.user_id || u.id || '');
    } catch {
        return null;
    }
}

async function extractErrorMessage(response, fallbackMsg) {
    try {
        const err = await response.json();
        if (typeof err.detail === 'string') return err.detail;
        if (Array.isArray(err.detail)) {
            return err.detail.map(e => `${e.loc ? e.loc.slice(-1)[0] + ': ' : ''}${e.msg}`).join(' | ');
        }
        return fallbackMsg;
    } catch {
        return `${fallbackMsg} (HTTP ${response.status})`;
    }
}

/**
 * Fetches the list of users from GET /api/users/admin
 */
window.loadUsersFromAPI = async function() {
    if (!tbody) return;
    tbody.innerHTML = `<tr><td colspan="5" class="px-6 py-8 text-center text-sm text-gray-500">Consultando usuarios en PostgreSQL...</td></tr>`;

    try {
        const res = await fetch('/api/users/admin?skip=0&limit=100', {
            method: 'GET',
            headers: getAuthHeaders()
        });

        if (res.status === 401) {
            showAlert("Sesión expirada. Redirigiendo...", "error");
            sessionStorage.clear();
            setTimeout(() => window.location.replace('index.html'), 1500);
            return;
        }

        if (res.status === 403) {
            showAlert("Acceso denegado: se requieren permisos de Administrador.", "error");
            return;
        }

        if (!res.ok) {
            throw new Error(await extractErrorMessage(res, "Error al obtener la lista de usuarios."));
        }

        const data = await res.json();
        usersList = Array.isArray(data) ? data : (data.items || []);
        window.applyFilters();
        pruneExpiredOrRegisteredInvitations();
        renderInvitationsTable();

    } catch (error) {
        console.error("Error loading users:", error);
        showAlert(error.message, "error");
        tbody.innerHTML = `<tr><td colspan="5" class="px-6 py-8 text-center text-sm text-red-500">Error: ${escapeHtmlUsers(error.message)}</td></tr>`;
    }
};

window.applyFilters = function() {
    const term = inputSearch ? inputSearch.value.trim().toLowerCase() : '';
    const role = selectRole ? selectRole.value : '';
    const status = selectStatus ? selectStatus.value : '';

    const filtered = usersList.filter(u => {
        const id = String(u.user_id || u.id || '').toLowerCase();
        const email = String(u.email || '').toLowerCase();
        const fullName = String(u.full_name || '').toLowerCase();

        const matchTerm = !term || id.includes(term) || email.includes(term) || fullName.includes(term);
        const matchRole = !role || String(u.role).toUpperCase() === role.toUpperCase();

        let matchStatus = true;
        if (status === 'activo') matchStatus = Boolean(u.is_active) === true;
        if (status === 'inactivo') matchStatus = Boolean(u.is_active) === false;

        return matchTerm && matchRole && matchStatus;
    });

    renderUsersTable(filtered);
};

function renderUsersTable(users) {
    if (!tbody) return;
    tbody.innerHTML = '';

    if (usersCount) {
        usersCount.innerText = `Mostrando ${users.length} de ${usersList.length} usuarios`;
    }

    if (users.length === 0) {
        if (window.UI && typeof window.UI.EmptyState === "function") {
            const tr = document.createElement('tr');
            const td = document.createElement('td');
            td.colSpan = 5;
            td.appendChild(window.UI.EmptyState({
                title: 'No se encontraron usuarios coincidentes.',
                subtitle: 'Prueba ajustando los filtros de búsqueda.',
                icon: 'user'
            }));
            tr.appendChild(td);
            tbody.appendChild(tr);
        } else {
            tbody.innerHTML = `<tr><td colspan="5" class="px-6 py-8 text-center text-sm text-gray-500">No se encontraron usuarios coincidentes.</td></tr>`;
        }
        return;
    }

    const currentUserId = getCurrentUserId();

    users.forEach(u => {
        const id = String(u.user_id || u.id);
        const name = escapeHtmlUsers(u.full_name || 'Sin Nombre');
        const email = escapeHtmlUsers(u.email || '');
        const role = String(u.role || 'USER').toUpperCase();
        const isActive = Boolean(u.is_active);
        const isSameUser = currentUserId && currentUserId === id;

        const createdAt = u.created_at ? new Date(u.created_at).toLocaleDateString('es-ES') : '—';

        const actions = isSameUser
            ? `<button type="button" data-action="edit" data-user-id="${escapeHtmlUsers(id)}" class="text-indigo-600 hover:text-indigo-900 mr-3 font-medium transition">
                   Editar
               </button>
               <span class="text-xs text-gray-400 italic" title="No puedes suspender ni eliminar tu propia cuenta desde este panel">Sesión actual</span>`
            : `<button type="button" data-action="edit" data-user-id="${escapeHtmlUsers(id)}" class="text-indigo-600 hover:text-indigo-900 mr-3 font-medium transition">
                   Editar
               </button>
               <button type="button" data-action="toggle-status" data-user-id="${escapeHtmlUsers(id)}" data-next-active="${!isActive}" class="${isActive ? 'text-amber-600 hover:text-amber-800' : 'text-emerald-600 hover:text-emerald-800'} mr-3 font-medium transition">
                   ${isActive ? 'Suspender' : 'Activar'}
               </button>
               <button type="button" data-action="delete" data-user-id="${escapeHtmlUsers(id)}" class="text-red-600 hover:text-red-800 font-medium transition">
                   Eliminar
               </button>`;

        const tr = document.createElement('tr');
        tr.className = "hover:bg-slate-50 transition-colors";
        tr.innerHTML = `
            <td class="px-6 py-4 whitespace-nowrap">
                <div class="font-semibold text-gray-900">${name}</div>
                <div class="text-xs text-gray-500">${email} <span class="text-gray-300">|</span> <span class="font-mono text-[11px] text-gray-400">${escapeHtmlUsers(id)}</span></div>
            </td>
            <td class="px-6 py-4 whitespace-nowrap">
                ${window.UI ? window.UI.Badge(role, 'info', false).outerHTML : escapeHtmlUsers(role)}
            </td>
            <td class="px-6 py-4 whitespace-nowrap">
                ${window.UI ? window.UI.Badge(isActive ? 'Activo' : 'Inactivo', isActive ? 'success' : 'danger').outerHTML : (isActive ? 'Activo' : 'Inactivo')}
            </td>
            <td class="px-6 py-4 whitespace-nowrap text-xs text-gray-500">
                ${createdAt}
            </td>
            <td class="px-6 py-4 whitespace-nowrap text-right text-sm font-medium">
                ${actions}
            </td>
        `;
        tbody.appendChild(tr);
    });
}

window.clearFilters = function() {
    if (inputSearch) inputSearch.value = '';
    if (selectRole) selectRole.value = '';
    if (selectStatus) selectStatus.value = '';
    window.applyFilters();
};

window.openNewUserModal = function() {
    originalUser = null;
    const form = document.getElementById('form-user');
    if (form) form.reset();

    document.getElementById('user-id').value = "";
    document.getElementById('modal-title').innerText = "Crear Nuevo Usuario";
    document.getElementById('modal-subtitle').innerText = "Establece las credenciales iniciales de acceso.";

    const inputPass = document.getElementById('user-password');
    inputPass.required = true;
    inputPass.placeholder = "8-128 caracteres (A-Z, a-z, 0-9 y símbolo)";
    document.getElementById('pass-hint').classList.add('hidden');

    document.getElementById('user-role').value = "USER";
    document.getElementById('user-status').value = "activo";
    document.getElementById('user-status').disabled = false;

    openUserModal();
};

window.editUser = function(id) {
    const user = usersList.find(u => String(u.user_id || u.id) === String(id));
    if (!user) {
        showAlert("Usuario no localizado.", "error");
        return;
    }

    originalUser = { ...user };
    const isSameUser = getCurrentUserId() === String(id);

    document.getElementById('user-id').value = id;
    document.getElementById('user-fullname').value = user.full_name || '';
    document.getElementById('user-email').value = user.email || '';
    document.getElementById('user-role').value = String(user.role || 'USER').toUpperCase();

    const statusSelect = document.getElementById('user-status');
    statusSelect.value = Boolean(user.is_active) ? 'activo' : 'inactivo';
    statusSelect.disabled = isSameUser;

    document.getElementById('modal-title').innerText = `Editar: ${user.full_name || user.email}`;
    document.getElementById('modal-subtitle').innerText = `ID: ${id}`;

    const inputPass = document.getElementById('user-password');
    inputPass.value = "";
    inputPass.required = false;
    inputPass.placeholder = "••••••••";
    document.getElementById('pass-hint').classList.remove('hidden');

    openUserModal();
};

function showUserModalError(message) {
    const errorBox = document.getElementById('user-modal-error');
    if (!errorBox) {
        showAlert(message, "error");
        return;
    }
    errorBox.textContent = message;
    errorBox.classList.remove('hidden');
}

function hideUserModalError() {
    const errorBox = document.getElementById('user-modal-error');
    if (!errorBox) return;
    errorBox.textContent = '';
    errorBox.classList.add('hidden');
}

function openUserModal() {
    if (!userModal) return;
    hideUserModalError();
    userModal.classList.remove('hidden');
    document.body.classList.add('overflow-hidden');
}

window.closeUserModal = function() {
    if (!userModal) return;
    hideUserModalError();
    userModal.classList.add('hidden');
    document.body.classList.remove('overflow-hidden');
};

/**
 * Saves user creation or updates via /api/users/admin/* endpoints
 */
async function saveUser(event) {
    event.preventDefault();
    hideUserModalError();

    const btnSave = document.getElementById('btn-save-user');
    btnSave.disabled = true;
    btnSave.innerText = "Guardando...";

    const userId = document.getElementById('user-id').value;
    const isEdit = userId !== "";

    const fullName = document.getElementById('user-fullname').value.trim();
    const email = document.getElementById('user-email').value.trim();
    const role = document.getElementById('user-role').value;
    const isActive = document.getElementById('user-status').value === 'activo';
    const password = document.getElementById('user-password').value;

    const headers = getAuthHeaders();

    try {
        const fullNameError = window.validateFullName(fullName);
        if (fullNameError) {
            throw new Error(fullNameError);
        }

        if (!isEdit) {
            const passwordError = window.validateNewPassword(password);
            if (passwordError) {
                throw new Error(passwordError);
            }

            const createRes = await fetch('/api/users/admin', {
                method: 'POST',
                headers: headers,
                body: JSON.stringify({
                    email: email,
                    full_name: fullName,
                    password: password
                })
            });

            if (!createRes.ok) {
                throw new Error(await extractErrorMessage(createRes, "Error al crear el usuario."));
            }

            const newUser = await createRes.json();
            const newId = newUser.user_id || newUser.id;

            if (role !== 'USER' && newId) {
                const roleRes = await fetch(`/api/users/admin/${newId}/role`, {
                    method: 'PATCH',
                    headers: headers,
                    body: JSON.stringify({ role: role })
                });
                if (!roleRes.ok) {
                    throw new Error(await extractErrorMessage(roleRes, "Usuario creado, pero falló la asignación de rol."));
                }
            }

            if (!isActive && newId) {
                const statusRes = await fetch(`/api/users/admin/${newId}/status`, {
                    method: 'PATCH',
                    headers: headers,
                    body: JSON.stringify({ is_active: false })
                });
                if (!statusRes.ok) {
                    throw new Error(await extractErrorMessage(statusRes, "Usuario creado, pero falló la desactivación."));
                }
            }

            showAlert(`Usuario "${fullName}" creado exitosamente.`, "success");

        } else {
            if (fullName !== (originalUser.full_name || '')) {
                const patchProfile = await fetch(`/api/users/admin/${userId}`, {
                    method: 'PATCH',
                    headers: headers,
                    body: JSON.stringify({ full_name: fullName })
                });
                if (!patchProfile.ok) {
                    throw new Error(await extractErrorMessage(patchProfile, "Error al actualizar el nombre."));
                }
            }

            if (email !== (originalUser.email || '')) {
                const patchEmail = await fetch(`/api/users/admin/${userId}/email`, {
                    method: 'PATCH',
                    headers: headers,
                    body: JSON.stringify({ email: email })
                });
                if (!patchEmail.ok) {
                    throw new Error(await extractErrorMessage(patchEmail, "Error al actualizar el correo electrónico."));
                }
            }

            if (role !== String(originalUser.role).toUpperCase()) {
                const patchRole = await fetch(`/api/users/admin/${userId}/role`, {
                    method: 'PATCH',
                    headers: headers,
                    body: JSON.stringify({ role: role })
                });
                if (!patchRole.ok) {
                    throw new Error(await extractErrorMessage(patchRole, "Error al actualizar el rol."));
                }
            }

            if (isActive !== Boolean(originalUser.is_active)) {
                const patchStatus = await fetch(`/api/users/admin/${userId}/status`, {
                    method: 'PATCH',
                    headers: headers,
                    body: JSON.stringify({ is_active: isActive })
                });
                if (!patchStatus.ok) {
                    throw new Error(await extractErrorMessage(patchStatus, "Error al actualizar el estado de la cuenta."));
                }
            }

            if (password !== "") {
                const passwordError = window.validateNewPassword(password);
                if (passwordError) {
                    throw new Error(passwordError);
                }
                const patchPwd = await fetch(`/api/users/admin/${userId}/password`, {
                    method: 'PATCH',
                    headers: headers,
                    body: JSON.stringify({ new_password: password })
                });
                if (!patchPwd.ok) {
                    throw new Error(await extractErrorMessage(patchPwd, "Error al restablecer la contraseña."));
                }
            }

            showAlert(`Usuario "${fullName}" actualizado con éxito.`, "success");
        }

        closeUserModal();
        await loadUsersFromAPI();

    } catch (error) {
        console.error("User operation error:", error);
        showUserModalError(error.message);
    } finally {
        btnSave.disabled = false;
        btnSave.innerText = "Guardar Cambios";
    }
}

window.toggleUserStatus = async function(userId, nextStatus, btnElement = null) {
    const user = usersList.find(u => String(u.user_id || u.id) === String(userId));
    const name = user ? (user.full_name || user.email) : userId;
    const actionLabel = nextStatus ? "activar" : "suspender";

    if (btnElement) {
        btnElement.disabled = true;
        btnElement.innerText = "Procesando...";
    }

    try {
        const res = await fetch(`/api/users/admin/${userId}/status`, {
            method: 'PATCH',
            headers: getAuthHeaders(),
            body: JSON.stringify({ is_active: Boolean(nextStatus) })
        });

        if (!res.ok) {
            throw new Error(await extractErrorMessage(res, `Error al ${actionLabel} la cuenta.`));
        }

        showAlert(`Cuenta de "${name}" ${nextStatus ? 'activada' : 'suspendida'} correctamente.`, "success");
        await loadUsersFromAPI();

    } catch (error) {
        console.error("Error toggling user status:", error);
        showAlert(error.message, "error");
        if (btnElement) {
            btnElement.disabled = false;
            btnElement.innerText = nextStatus ? 'Activar' : 'Suspender';
        }
    }
};

function showAlert(message, type = "success") {
    if (!alertBox) return;
    if (window.UI && typeof window.UI.Alert === "function") {
        window.UI.Alert(alertBox, message, type === "error" ? "error" : "success", { autoHideMs: 5000 });
        return;
    }
    alertBox.textContent = message;
    alertBox.classList.remove('hidden');
    alertBox.className = type === "error"
        ? "mb-6 p-4 rounded-xl text-sm bg-red-50 border border-red-200 text-red-700 shadow-sm"
        : "mb-6 p-4 rounded-xl text-sm bg-emerald-50 border border-emerald-200 text-emerald-700 shadow-sm";
    setTimeout(() => alertBox.classList.add('hidden'), 5000);
}

// ============================================================================
// USER INVITATION MODULE (MODAL + SEND + LOCALSTORAGE)
// ============================================================================

window.openInviteUserModal = function() {
    const inviteModal = document.getElementById('modal-invite');
    const inviteForm = document.getElementById('form-invite');
    const linkBox = document.getElementById('invite-link-box');
    const roleSelect = document.getElementById('invite-role');

    if (inviteForm) inviteForm.reset();
    if (linkBox) linkBox.classList.add('hidden');
    if (roleSelect) roleSelect.value = "USER";

    if (inviteModal) {
        inviteModal.classList.remove('hidden');
        document.body.classList.add('overflow-hidden');
    }
};

window.closeInviteModal = function() {
    const inviteModal = document.getElementById('modal-invite');
    if (inviteModal) {
        inviteModal.classList.add('hidden');
        document.body.classList.remove('overflow-hidden');
    }
};

window.copyInvitationLink = async function() {
    const inputUrl = document.getElementById('invite-generated-url');
    if (!inputUrl || !inputUrl.value) return;
    try {
        await navigator.clipboard.writeText(inputUrl.value);
        showAlert("Enlace de invitación copiado al portapapeles.", "success");
    } catch {
        inputUrl.select();
        document.execCommand('copy');
    }
};

function readLocalInvitations() {
    try {
        const raw = localStorage.getItem(STORAGE_INVITES_KEY);
        const parsed = raw ? JSON.parse(raw) : [];
        return Array.isArray(parsed) ? parsed : [];
    } catch {
        return [];
    }
}

function saveLocalInvitations() {
    try {
        localStorage.setItem(STORAGE_INVITES_KEY, JSON.stringify(pendingInvitationsList));
    } catch (e) {
        console.error("Could not save to localStorage:", e);
    }
}

function pruneExpiredOrRegisteredInvitations() {
    const now = Date.now();
    const registeredEmails = new Set(
        usersList.map(u => String(u.email || '').trim().toLowerCase())
    );

    // Always read from localStorage before filtering to avoid overwriting with []
    pendingInvitationsList = readLocalInvitations().filter(inv => {
        const emailLower = String(inv.email || '').trim().toLowerCase();
        if (!emailLower) return false;
        const notRegistered = !registeredEmails.has(emailLower);
        const expMs = inv.expires_at ? Date.parse(inv.expires_at) : NaN;
        const notExpired = Number.isNaN(expMs) || expMs > now;
        return notRegistered && notExpired;
    });

    saveLocalInvitations();
}

async function sendUserInvitation(event) {
    event.preventDefault();

    const btnInvite = document.getElementById('btn-send-invite');
    if (btnInvite) {
        btnInvite.disabled = true;
        btnInvite.innerText = "Enviando correo...";
    }

    const email = document.getElementById('invite-email').value.trim();

    try {
        const res = await fetch('/api/auth/invite', {
            method: 'POST',
            headers: getAuthHeaders(),
            body: JSON.stringify({ email })
        });

        if (!res.ok) {
            throw new Error(await extractErrorMessage(res, "No se pudo enviar la invitación por correo."));
        }

        // Start from persisted localStorage state
        pendingInvitationsList = readLocalInvitations().filter(
            inv => String(inv.email || '').trim().toLowerCase() !== email.toLowerCase()
        );

        pendingInvitationsList.unshift({
            invitation_id: `INV-${Date.now()}`,
            email: email,
            full_name: null,
            role: 'USER',
            expires_at: new Date(Date.now() + 30 * 60 * 1000).toISOString()
        });

        saveLocalInvitations();
        renderInvitationsTable();

        closeInviteModal();
        showAlert(`Invitación enviada por correo electrónico a ${email}.`, "success");
    } catch (error) {
        console.error("Error inviting user:", error);
        showAlert(error.message, "error");
    } finally {
        if (btnInvite) {
            btnInvite.disabled = false;
            btnInvite.innerText = "Enviar Invitación";
        }
    }
}

// ============================================================================
// PENDING INVITATIONS MODULE
// ============================================================================

window.loadPendingInvitations = async function() {
    const tbodyInv = document.getElementById('invitations-table-body');
    if (!tbodyInv) return;

    try {
        pruneExpiredOrRegisteredInvitations();
        renderInvitationsTable();
    } catch (error) {
        console.error("Error loading invitations:", error);
        tbodyInv.innerHTML = `<tr><td colspan="4" class="px-6 py-6 text-center text-xs text-red-500">Error: ${escapeHtmlUsers(error.message)}</td></tr>`;
    }
};

function renderInvitationsTable() {
    const tbodyInv = document.getElementById('invitations-table-body');
    const badge = document.getElementById('pending-invites-badge');
    if (!tbodyInv) return;

    if (badge) {
        badge.innerText = pendingInvitationsList.length;
    }

    if (pendingInvitationsList.length === 0) {
        tbodyInv.innerHTML = `
            <tr>
                <td colspan="4" class="px-6 py-6 text-center text-xs text-gray-500">
                    No hay invitaciones pendientes de aceptación.
                </td>
            </tr>
        `;
        return;
    }

    tbodyInv.innerHTML = '';

    pendingInvitationsList.forEach(inv => {
        const id = String(inv.invitation_id || inv.id);
        const name = escapeHtmlUsers(inv.full_name || 'Sin nombre especificado');
        const email = escapeHtmlUsers(inv.email || '');
        const role = escapeHtmlUsers(String(inv.role || 'USER').toUpperCase());
        const expiresText = inv.expires_at
            ? `Expira a las ${new Date(inv.expires_at).toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' })}`
            : 'Pendiente de activación';

        const tr = document.createElement('tr');
        tr.className = "hover:bg-slate-50 transition-colors";
        tr.innerHTML = `
            <td class="px-6 py-4 whitespace-nowrap">
                <div class="font-semibold text-gray-900">${name}</div>
                <div class="text-xs text-gray-500">${email}</div>
            </td>
            <td class="px-6 py-4 whitespace-nowrap">
                <span class="inline-block px-2.5 py-0.5 rounded text-xs font-semibold bg-indigo-50 text-indigo-700">
                    ${role}
                </span>
            </td>
            <td class="px-6 py-4 whitespace-nowrap">
                <span class="px-2.5 py-0.5 inline-flex text-xs font-semibold rounded-full bg-amber-100 text-amber-800">
                    Pendiente
                </span>
                <div class="text-[11px] text-gray-400 mt-0.5">${expiresText}</div>
            </td>
            <td class="px-6 py-4 whitespace-nowrap text-right text-xs font-medium space-x-3">
                <button type="button" data-action="resend-invite" data-id="${escapeHtmlUsers(id)}" data-email="${email}" class="text-indigo-600 hover:text-indigo-900 font-medium transition">
                    Reenviar código
                </button>
                <span class="text-[11px] text-gray-400" title="Los códigos caducan automáticamente a los 30 minutos y son de un solo uso">
                    Caduca auto (30m)
                </span>
            </td>
        `;
        tbodyInv.appendChild(tr);
    });
}

window.resendInvitation = async function(invitationId, email) {
    try {
        const res = await fetch('/api/auth/invite', {
            method: 'POST',
            headers: getAuthHeaders(),
            body: JSON.stringify({ email })
        });

        if (!res.ok) {
            throw new Error(await extractErrorMessage(res, "No se pudo reenviar la invitación."));
        }

        pendingInvitationsList = readLocalInvitations();
        const inv = pendingInvitationsList.find(
            i => String(i.invitation_id || i.id) === String(invitationId)
        );
        if (inv) {
            inv.expires_at = new Date(Date.now() + 30 * 60 * 1000).toISOString();
            saveLocalInvitations();
        }

        renderInvitationsTable();
        showAlert(`Nuevo código de invitación enviado a ${email}.`, "success");
    } catch (error) {
        showAlert(error.message, "error");
    }
};

// ============================================================================
// ADMINISTRATIVE USER DELETION MODULE (DELETE /api/users/admin/{id})
// ============================================================================

function closeDeleteUserModal() {
    userIdToDelete = null;
    const modal = document.getElementById('modal-confirm-delete-user');
    if (modal) {
        modal.classList.add('hidden');
        document.body.classList.remove('overflow-hidden');
    }
}

window.requestUserDeletion = function(userId, fullName, email) {
    const myId = getCurrentUserId();
    if (myId && String(userId) === String(myId)) {
        showAlert("No puedes eliminar tu propia cuenta de administrador desde este panel.", "error");
        return;
    }

    userIdToDelete = userId;
    const modal = document.getElementById('modal-confirm-delete-user');
    const nameEl = document.getElementById('delete-user-name');
    const emailEl = document.getElementById('delete-user-email');

    if (modal && nameEl && emailEl) {
        nameEl.textContent = fullName || 'Usuario';
        emailEl.textContent = email || '';
        modal.classList.remove('hidden');
        document.body.classList.add('overflow-hidden');
    } else {
        executeUserDeletion();
    }
};

async function executeUserDeletion() {
    if (!userIdToDelete) return;
    const btn = document.getElementById('btn-confirm-delete-user');
    if (btn) {
        btn.disabled = true;
        btn.textContent = 'Eliminando...';
    }

    try {
        const res = await fetch(`/api/users/admin/${encodeURIComponent(userIdToDelete)}`, {
            method: 'DELETE',
            headers: getAuthHeaders()
        });

        if (!res.ok) {
            throw new Error(await extractErrorMessage(res, "No se pudo eliminar el usuario."));
        }

        closeDeleteUserModal();
        showAlert("Usuario eliminado permanentemente.", "success");
        await window.loadUsersFromAPI();
    } catch (error) {
        showAlert(error.message, "error");
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.textContent = 'Eliminar Usuario';
        }
        userIdToDelete = null;
    }
}