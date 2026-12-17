/**
 * IO_moon - Profile Editing, 2FA, Google OAuth, Data Export, and Account Deletion Logic
 * File: js/profile.js
 */

let currentUser = null;
let googleLinkPopup = null;
let twoFactorState = {
    enabled: false,
    pendingAction: null, // 'enable' | 'disable'
    challengeId: null
};
let accountDeletionState = {
    challengeId: null
};

document.addEventListener('DOMContentLoaded', async () => {
    if (typeof verifyAccess === 'function') {
        const user = await verifyAccess();
        if (!user) return;
        currentUser = user.user || user;
        await loadProfileData(currentUser);
    } else {
        await loadProfileData();
    }

    await fetch2FAStatus();

    const formProfile = document.getElementById('form-profile');
    if (formProfile) {
        formProfile.addEventListener('submit', saveProfile);
    }

    const btnReset = document.getElementById('btn-reset-profile');
    if (btnReset) {
        btnReset.addEventListener('click', () => loadProfileData(null));
    }

    // 2FA events
    const btnToggle2FA = document.getElementById('btn-2fa-toggle');
    if (btnToggle2FA) {
        btnToggle2FA.addEventListener('click', start2FAFlow);
    }

    const btnVerify2FA = document.getElementById('btn-2fa-verify');
    if (btnVerify2FA) {
        btnVerify2FA.addEventListener('click', confirm2FACode);
    }

    const btnCancel2FA = document.getElementById('btn-2fa-cancel');
    if (btnCancel2FA) {
        btnCancel2FA.addEventListener('click', cancel2FAFlow);
    }

    const inputCode2FA = document.getElementById('twofa-code-input');
    if (inputCode2FA) {
        inputCode2FA.addEventListener('input', (e) => {
            e.target.value = e.target.value.replace(/\D/g, '').slice(0, 8);
        });
        inputCode2FA.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') {
                e.preventDefault();
                confirm2FACode();
            }
        });
    }

    // Google OAuth events
    const btnGoogleToggle = document.getElementById('btn-google-link-toggle');
    if (btnGoogleToggle) {
        btnGoogleToggle.addEventListener('click', toggleGoogleLink);
    }

    // Privacy events: Data export and account deletion
    const btnExportData = document.getElementById('btn-export-user-data');
    if (btnExportData) {
        btnExportData.addEventListener('click', exportPersonalData);
    }

    const btnRequestDeletion = document.getElementById('btn-request-account-deletion');
    if (btnRequestDeletion) {
        btnRequestDeletion.addEventListener('click', requestAccountDeletion);
    }

    const btnConfirmDeletion = document.getElementById('btn-confirm-account-deletion');
    if (btnConfirmDeletion) {
        btnConfirmDeletion.addEventListener('click', confirmAccountDeletion);
    }

    const btnCancelDeletion = document.getElementById('btn-deletion-cancel');
    if (btnCancelDeletion) {
        btnCancelDeletion.addEventListener('click', cancelAccountDeletion);
    }

    const inputDeletionCode = document.getElementById('deletion-code-input');
    if (inputDeletionCode) {
        inputDeletionCode.addEventListener('input', (e) => {
            e.target.value = e.target.value.replace(/\D/g, '').slice(0, 8);
        });
        inputDeletionCode.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') {
                e.preventDefault();
                confirmAccountDeletion();
            }
        });
    }
});

function getAuthHeaders() {
    const token = sessionStorage.getItem('access_token');
    return {
        'Accept': 'application/json',
        'Content-Type': 'application/json',
        ...(token ? { 'Authorization': `Bearer ${token}` } : {})
    };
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

async function loadProfileData(preloadedData = null) {
    try {
        let user = preloadedData;

        if (!user) {
            const response = await fetch('/api/users/me', {
                method: 'GET',
                headers: getAuthHeaders()
            });

            if (response.status === 401) {
                sessionStorage.clear();
                window.location.replace('index.html');
                return;
            }

            if (!response.ok) {
                throw new Error(await extractErrorMessage(response, "No se pudo obtener la información del perfil."));
            }

            const data = await response.json();
            user = data.user || data;
            currentUser = user;
            sessionStorage.setItem('user', JSON.stringify(user));
        }

        const fullName = user.full_name || '';
        const email = user.email || '';
        const userId = user.user_id || 'N/A';
        const role = String(user.role || 'USER').toUpperCase();
        const isActive = user.is_active !== false;
        const isAdmin = role === 'ADMIN';

        // 1. Populate form
        document.getElementById('profile-username').value = fullName;
        const emailInput = document.getElementById('profile-email');
        emailInput.value = email;
        emailInput.readOnly = !isAdmin;
        if (!isAdmin) {
            emailInput.title = "Solo un administrador puede modificar el correo electrónico.";
            emailInput.classList.add('opacity-70', 'cursor-not-allowed');
        }

        const currentPassInput = document.getElementById('profile-current-password');
        if (currentPassInput) currentPassInput.value = '';
        document.getElementById('profile-new-password').value = '';
        document.getElementById('profile-confirm-password').value = '';

        // 2. Update sidebar card and integrations status
        document.getElementById('card-username').innerText = fullName || 'Sin Nombre';
        document.getElementById('card-email').innerText = email || 'Sin Email';
        document.getElementById('card-role').innerText = role;
        document.getElementById('card-user-id').innerText = userId;

        renderGoogleStatus(Boolean(user.google_linked));

        const statusBadge = document.getElementById('card-status');
        if (statusBadge) {
            statusBadge.innerText = isActive ? 'Activo' : 'Inactivo';
            statusBadge.className = isActive
                ? 'px-3 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700'
                : 'px-3 py-1 rounded-full text-xs font-semibold bg-red-50 text-red-700';
        }

        if (typeof user.two_factor_enabled === 'boolean') {
            twoFactorState.enabled = user.two_factor_enabled;
            render2FAStatus();
        }

        const initials = (fullName ? fullName.substring(0, 2) : (email ? email.substring(0, 2) : 'US')).toUpperCase();
        document.getElementById('avatar-placeholder').innerText = initials;

    } catch (error) {
        console.error("Error loading profile:", error);
        showAlert(error.message, "error");
    }
}

/* ============================================================================
 * TWO-FACTOR AUTHENTICATION (2FA) MANAGEMENT
 * ============================================================================ */

async function fetch2FAStatus() {
    try {
        const res = await fetch('/api/auth/2fa/status', {
            method: 'GET',
            headers: getAuthHeaders()
        });

        if (res.ok) {
            const data = await res.json();
            const isEnabled = Boolean(
                data.two_factor_enabled ?? data.enabled ?? Object.values(data).find(v => typeof v === 'boolean') ?? false
            );
            twoFactorState.enabled = isEnabled;

            if (currentUser) {
                currentUser.two_factor_enabled = isEnabled;
                sessionStorage.setItem('user', JSON.stringify(currentUser));
            }
        }
    } catch (error) {
        console.error("Error fetching 2FA status:", error);
    } finally {
        render2FAStatus();
    }
}

function render2FAStatus() {
    const pill = document.getElementById('twofa-status-pill');
    const cardBadge = document.getElementById('card-2fa-badge');
    const btnToggle = document.getElementById('btn-2fa-toggle');

    if (pill) {
        pill.innerText = twoFactorState.enabled ? 'Activado' : 'Desactivado';
        pill.className = twoFactorState.enabled
            ? 'px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200'
            : 'px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-100 text-slate-600 border border-slate-200';
    }

    if (cardBadge) {
        cardBadge.innerText = twoFactorState.enabled ? '2FA Activo' : '2FA Inactivo';
        cardBadge.className = twoFactorState.enabled
            ? 'px-3 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700'
            : 'px-3 py-1 rounded-full text-xs font-semibold bg-slate-100 text-slate-600';
    }

    if (btnToggle) {
        if (twoFactorState.enabled) {
            btnToggle.innerText = 'Desactivar 2FA';
            btnToggle.className = 'px-4 py-2 rounded-lg text-sm font-medium border border-red-200 bg-red-50 hover:bg-red-100 text-red-700 transition';
        } else {
            btnToggle.innerText = 'Activar 2FA';
            btnToggle.className = 'px-4 py-2 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-700 text-white shadow-sm transition';
        }
    }
}

async function start2FAFlow() {
    const action = twoFactorState.enabled ? 'disable' : 'enable';
    const endpoint = action === 'enable' ? '/api/auth/2fa/enable' : '/api/auth/2fa/disable';
    const btnToggle = document.getElementById('btn-2fa-toggle');

    btnToggle.disabled = true;
    btnToggle.innerText = 'Solicitando código...';

    try {
        const res = await fetch(endpoint, {
            method: 'POST',
            headers: getAuthHeaders()
        });

        if (!res.ok) {
            throw new Error(await extractErrorMessage(res, "No se pudo iniciar la verificación en dos pasos."));
        }

        const data = await res.json();
        const challengeId = data.challenge_id || data.id;

        if (!challengeId) {
            throw new Error("El servidor no devolvió un identificador de desafío (challenge_id).");
        }

        twoFactorState.pendingAction = action;
        twoFactorState.challengeId = challengeId;

        const challengeBox = document.getElementById('twofa-challenge-box');
        const titleEl = document.getElementById('twofa-challenge-title');
        const descEl = document.getElementById('twofa-challenge-desc');
        const codeInput = document.getElementById('twofa-code-input');

        if (titleEl) {
            titleEl.innerText = action === 'enable'
                ? 'Confirma la activación del 2FA'
                : 'Confirma la desactivación del 2FA';
        }
        if (descEl) {
            descEl.innerText = data.message || 'Introduce el código numérico de 8 dígitos enviado a tu correo.';
        }
        if (codeInput) {
            codeInput.value = '';
        }
        if (challengeBox) {
            challengeBox.classList.remove('hidden');
            codeInput?.focus();
        }

        showAlert("Código de verificación enviado. Revisa tu correo electrónico.", "success");

    } catch (error) {
        console.error("Error starting 2FA flow:", error);
        showAlert(error.message, "error");
    } finally {
        btnToggle.disabled = false;
        render2FAStatus();
    }
}

async function confirm2FACode() {
    const codeInput = document.getElementById('twofa-code-input');
    const btnVerify = document.getElementById('btn-2fa-verify');
    const code = (codeInput?.value || '').trim();

    if (!twoFactorState.challengeId || !twoFactorState.pendingAction) {
        showAlert("La solicitud de verificación ha expirado. Vuelve a intentarlo.", "error");
        cancel2FAFlow();
        return;
    }

    if (!/^[0-9]{8}$/.test(code)) {
        showAlert("El código debe contener exactamente 8 dígitos numéricos.", "error");
        codeInput?.focus();
        return;
    }

    const endpoint = twoFactorState.pendingAction === 'enable'
        ? '/api/auth/2fa/enable/verify'
        : '/api/auth/2fa/disable/verify';

    btnVerify.disabled = true;
    btnVerify.innerText = 'Verificando...';

    try {
        const res = await fetch(endpoint, {
            method: 'POST',
            headers: getAuthHeaders(),
            body: JSON.stringify({
                challenge_id: twoFactorState.challengeId,
                code: code
            })
        });

        if (!res.ok) {
            throw new Error(await extractErrorMessage(res, "Código incorrecto o caducado."));
        }

        const wasEnabling = twoFactorState.pendingAction === 'enable';
        cancel2FAFlow();
        await fetch2FAStatus();

        showAlert(
            wasEnabling
                ? "Autenticación en dos pasos (2FA) activada correctamente."
                : "Autenticación en dos pasos (2FA) desactivada.",
            "success"
        );

    } catch (error) {
        console.error("Error verifying 2FA code:", error);
        showAlert(error.message, "error");
    } finally {
        btnVerify.disabled = false;
        btnVerify.innerText = 'Confirmar Código';
    }
}

function cancel2FAFlow() {
    twoFactorState.pendingAction = null;
    twoFactorState.challengeId = null;

    const challengeBox = document.getElementById('twofa-challenge-box');
    const codeInput = document.getElementById('twofa-code-input');

    if (codeInput) codeInput.value = '';
    if (challengeBox) challengeBox.classList.add('hidden');
}

/* ============================================================================
 * GOOGLE OAUTH 2.0 LINKING AND UNLINKING
 *   POST   /api/auth/google/link -> returns { authorization_url } + session cookie
 *   GET    /api/auth/google/link/callback -> postMessage({ type: "google-auth-result", ... })
 *   DELETE /api/auth/google/link -> 204 No Content
 * ============================================================================ */

function renderGoogleStatus(isLinked) {
    const pill = document.getElementById('google-link-pill');
    const btn = document.getElementById('btn-google-link-toggle');
    const accountTypeEl = document.getElementById('card-account-type');

    if (accountTypeEl) {
        accountTypeEl.innerText = isLinked ? 'Local + Google Vinculado' : 'Local';
    }

    if (pill) {
        pill.innerText = isLinked ? 'Vinculada' : 'No vinculada';
        pill.className = isLinked
            ? 'px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200'
            : 'px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-100 text-slate-600 border border-slate-200';
    }

    if (btn) {
        btn.disabled = false;
        if (isLinked) {
            btn.innerText = 'Desvincular Google';
            btn.className = 'px-4 py-2 rounded-lg text-sm font-medium border border-red-200 bg-red-50 hover:bg-red-100 text-red-700 transition';
        } else {
            btn.innerText = 'Vincular con Google';
            btn.className = 'px-4 py-2 rounded-lg text-sm font-medium bg-[#4285F4] hover:bg-[#3367D6] text-white shadow-sm transition';
        }
    }
}

async function toggleGoogleLink() {
    if (Boolean(currentUser?.google_linked)) {
        await unlinkGoogleAccount();
    } else {
        await linkGoogleAccount();
    }
}

async function linkGoogleAccount() {
    const btn = document.getElementById('btn-google-link-toggle');

    // Open popup synchronously inside click handler so the browser does not block it
    const width = 520;
    const height = 640;
    const left = Math.round(window.screenX + (window.outerWidth - width) / 2);
    const top = Math.round(window.screenY + (window.outerHeight - height) / 2);

    googleLinkPopup = window.open(
        'about:blank',
        'io_moon_google_link',
        `width=${width},height=${height},left=${left},top=${top},resizable=yes,scrollbars=yes`
    );

    if (!googleLinkPopup || googleLinkPopup.closed) {
        googleLinkPopup = null;
        showAlert("El navegador bloqueó la ventana emergente. Permite los popups para este sitio e inténtalo de nuevo.", "error");
        return;
    }

    if (btn) {
        btn.disabled = true;
        btn.innerText = 'Conectando con Google...';
    }

    try {
        const res = await fetch('/api/auth/google/link', {
            method: 'POST',
            credentials: 'same-origin',
            redirect: 'manual',
            headers: getAuthHeaders()
        });

        if (res.type === 'opaqueredirect' || res.status === 0) {
            googleLinkPopup.close();
            throw new Error("El backend devolvió una redirección 302 en POST /api/auth/google/link que el navegador bloquea. Debe devolver la URL de Google en JSON.");
        }

        if (res.status === 401) {
            googleLinkPopup.close();
            sessionStorage.clear();
            window.location.replace('index.html');
            return;
        }

        if (!res.ok) {
            googleLinkPopup.close();
            throw new Error(await extractErrorMessage(res, "No se pudo iniciar la vinculación con Google."));
        }

        const data = await res.json();
        const authUrl = data.authorization_url || data.redirect_url || data.url;
        if (!authUrl) {
            googleLinkPopup.close();
            throw new Error("El servidor no devolvió la URL de autorización de Google.");
        }

        googleLinkPopup.location.href = authUrl;

    } catch (error) {
        console.error("Error linking Google account:", error);
        if (googleLinkPopup && !googleLinkPopup.closed) googleLinkPopup.close();
        googleLinkPopup = null;
        showAlert(error.message, "error");
        renderGoogleStatus(Boolean(currentUser?.google_linked));
    }
}

window.addEventListener('message', async (event) => {
    if (event.origin !== window.location.origin) return;
    if (!googleLinkPopup || event.source !== googleLinkPopup) return;

    const msg = event.data;
    if (!msg || msg.type !== 'google-auth-result') return;

    if (googleLinkPopup && !googleLinkPopup.closed) {
        googleLinkPopup.close();
    }
    googleLinkPopup = null;

    if (!msg.success) {
        const detail = msg.data?.detail || "No se pudo vincular la cuenta de Google.";
        showAlert(detail, "error");
        renderGoogleStatus(Boolean(currentUser?.google_linked));
        return;
    }

    showAlert(msg.data?.message || "Cuenta de Google vinculada correctamente.", "success");
    await loadProfileData(null);
});

async function unlinkGoogleAccount() {
    const btn = document.getElementById('btn-google-link-toggle');
    if (btn) {
        btn.disabled = true;
        btn.innerText = 'Desvinculando...';
    }

    try {
        const res = await fetch('/api/auth/google/link', {
            method: 'DELETE',
            headers: getAuthHeaders()
        });

        if (res.status === 401) {
            sessionStorage.clear();
            window.location.replace('index.html');
            return;
        }

        if (!res.ok) {
            throw new Error(await extractErrorMessage(res, "No se pudo desvincular la cuenta de Google."));
        }

        if (currentUser) {
            currentUser.google_linked = false;
            sessionStorage.setItem('user', JSON.stringify(currentUser));
        }
        renderGoogleStatus(false);
        showAlert("Cuenta de Google desvinculada correctamente.", "success");

    } catch (error) {
        console.error("Error unlinking Google account:", error);
        showAlert(error.message, "error");
        renderGoogleStatus(Boolean(currentUser?.google_linked));
    }
}

/* ============================================================================
 * PRIVACY: PERSONAL DATA EXPORT (GET /api/users/me/data)
 * ============================================================================ */

async function exportPersonalData() {
    const btnExport = document.getElementById('btn-export-user-data');
    if (btnExport) {
        btnExport.disabled = true;
        btnExport.innerText = 'Preparando JSON...';
    }

    try {
        const res = await fetch('/api/users/me/data', {
            method: 'GET',
            headers: getAuthHeaders()
        });

        if (res.status === 401) {
            sessionStorage.clear();
            window.location.replace('index.html');
            return;
        }

        if (!res.ok) {
            throw new Error(await extractErrorMessage(res, "No se pudieron exportar los datos personales."));
        }

        const exportData = await res.json();
        const jsonPretty = JSON.stringify(exportData, null, 2);
        const blob = new Blob([jsonPretty], { type: 'application/json;charset=utf-8' });
        const url = URL.createObjectURL(blob);

        const dateStr = new Date().toISOString().split('T')[0];
        const a = document.createElement('a');
        a.href = url;
        a.download = `io_moon_datos_personales_${dateStr}.json`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);

        showAlert("Exportación descargada correctamente en formato JSON.", "success");

    } catch (error) {
        console.error("Error exporting personal data:", error);
        showAlert(error.message, "error");
    } finally {
        if (btnExport) {
            btnExport.disabled = false;
            btnExport.innerText = 'Descargar JSON';
        }
    }
}

/* ============================================================================
 * PRIVACY: TWO-STEP ACCOUNT DELETION
 *   POST /api/users/me/deletion/request -> { challenge_id }
 *   POST /api/users/me/deletion/confirm -> { challenge_id, code, confirmation: true }
 * ============================================================================ */

async function requestAccountDeletion() {
    const btnRequest = document.getElementById('btn-request-account-deletion');
    if (btnRequest) {
        btnRequest.disabled = true;
        btnRequest.innerText = 'Enviando código...';
    }

    try {
        const res = await fetch('/api/users/me/deletion/request', {
            method: 'POST',
            headers: getAuthHeaders()
        });

        if (res.status === 401) {
            sessionStorage.clear();
            window.location.replace('index.html');
            return;
        }

        if (!res.ok) {
            throw new Error(await extractErrorMessage(res, "No se pudo solicitar la eliminación de la cuenta."));
        }

        const data = await res.json();
        const challengeId = data.challenge_id || data.id;

        if (!challengeId) {
            throw new Error("El servidor no devolvió un identificador de verificación (challenge_id).");
        }

        accountDeletionState.challengeId = challengeId;

        const box = document.getElementById('account-deletion-challenge-box');
        const descEl = document.getElementById('deletion-challenge-desc');
        const codeInput = document.getElementById('deletion-code-input');
        const checkbox = document.getElementById('deletion-confirm-checkbox');

        if (descEl) {
            descEl.innerText = data.message || 'Introduce el código numérico de 8 dígitos enviado a tu correo electrónico y marca la casilla de confirmación.';
        }
        if (codeInput) codeInput.value = '';
        if (checkbox) checkbox.checked = false;
        if (box) {
            box.classList.remove('hidden');
            codeInput?.focus();
        }

        showAlert("Código de confirmación enviado a tu correo electrónico.", "success");

    } catch (error) {
        console.error("Error requesting account deletion:", error);
        showAlert(error.message, "error");
    } finally {
        if (btnRequest) {
            btnRequest.disabled = false;
            btnRequest.innerText = 'Solicitar Eliminación';
        }
    }
}

async function confirmAccountDeletion() {
    const codeInput = document.getElementById('deletion-code-input');
    const checkbox = document.getElementById('deletion-confirm-checkbox');
    const btnConfirm = document.getElementById('btn-confirm-account-deletion');
    const code = (codeInput?.value || '').trim();

    if (!accountDeletionState.challengeId) {
        showAlert("La solicitud de eliminación ha expirado. Vuelve a solicitar el código.", "error");
        cancelAccountDeletion();
        return;
    }

    if (!checkbox?.checked) {
        showAlert("Debes marcar la casilla confirmando que deseas eliminar tu cuenta permanentemente.", "error");
        checkbox?.focus();
        return;
    }

    if (!/^[0-9]{8}$/.test(code)) {
        showAlert("El código de confirmación debe tener exactamente 8 dígitos numéricos.", "error");
        codeInput?.focus();
        return;
    }

    if (btnConfirm) {
        btnConfirm.disabled = true;
        btnConfirm.innerText = 'Eliminando cuenta...';
    }

    try {
        const res = await fetch('/api/users/me/deletion/confirm', {
            method: 'POST',
            headers: getAuthHeaders(),
            body: JSON.stringify({
                challenge_id: accountDeletionState.challengeId,
                code: code,
                confirmation: true
            })
        });

        if (!res.ok) {
            throw new Error(await extractErrorMessage(res, "No se pudo confirmar la eliminación de la cuenta. Verifica el código."));
        }

        sessionStorage.clear();
        localStorage.removeItem('io_moon_pending_invitations');
        window.location.replace('index.html?deleted=1');

    } catch (error) {
        console.error("Error confirming account deletion:", error);
        showAlert(error.message, "error");
    } finally {
        if (btnConfirm) {
            btnConfirm.disabled = false;
            btnConfirm.innerText = 'Eliminar Cuenta Definitivamente';
        }
    }
}

function cancelAccountDeletion() {
    accountDeletionState.challengeId = null;

    const box = document.getElementById('account-deletion-challenge-box');
    const codeInput = document.getElementById('deletion-code-input');
    const checkbox = document.getElementById('deletion-confirm-checkbox');

    if (codeInput) codeInput.value = '';
    if (checkbox) checkbox.checked = false;
    if (box) box.classList.add('hidden');
}

/* ============================================================================
 * SAVING PERSONAL DATA AND PASSWORD
 * ============================================================================ */

async function saveProfile(event) {
    event.preventDefault();

    const btnSave = document.getElementById('btn-save-profile');
    const fullName = document.getElementById('profile-username').value.trim();
    const email = document.getElementById('profile-email').value.trim();
    const currentPassword = document.getElementById('profile-current-password')?.value || '';
    const newPassword = document.getElementById('profile-new-password')?.value || '';
    const confirmPassword = document.getElementById('profile-confirm-password')?.value || '';

    const fullNameError = window.validateFullName(fullName);
    if (fullNameError) {
        showAlert(fullNameError, "error");
        return;
    }

    const wantsPasswordChange = newPassword !== '' || confirmPassword !== '' || currentPassword !== '';
    if (wantsPasswordChange) {
        if (!currentPassword) {
            showAlert("Debes introducir tu contraseña actual para establecer una nueva.", "error");
            return;
        }
        const passwordError = window.validateNewPassword(newPassword);
        if (passwordError) {
            showAlert(passwordError, "error");
            return;
        }
        if (newPassword !== confirmPassword) {
            showAlert("La nueva contraseña y su confirmación no coinciden.", "error");
            return;
        }
    }

    const userId = currentUser?.user_id;
    const isAdmin = String(currentUser?.role || '').toUpperCase() === 'ADMIN';

    btnSave.disabled = true;
    btnSave.innerHTML = "<span>Guardando...</span>";

    const headers = getAuthHeaders();
    let hasChanges = false;

    try {
        // 1. Update own name -> PATCH /api/users/me
        if (fullName !== (currentUser?.full_name || '')) {
            const resProfile = await fetch('/api/users/me', {
                method: 'PATCH',
                headers: headers,
                body: JSON.stringify({ full_name: fullName })
            });

            if (!resProfile.ok) {
                throw new Error(await extractErrorMessage(resProfile, "Error al actualizar el nombre."));
            }

            const updatedUser = await resProfile.json();
            currentUser = { ...currentUser, ...updatedUser };
            sessionStorage.setItem('user', JSON.stringify(currentUser));
            hasChanges = true;
        }

        // 2. Update email (only if ADMIN and changed) -> PATCH /api/users/admin/{user_id}/email
        if (isAdmin && userId && email !== (currentUser?.email || '')) {
            const resEmail = await fetch(`/api/users/admin/${userId}/email`, {
                method: 'PATCH',
                headers: headers,
                body: JSON.stringify({ email: email })
            });

            if (!resEmail.ok) {
                throw new Error(await extractErrorMessage(resEmail, "Error al actualizar el correo electrónico."));
            }

            const updatedUser = await resEmail.json();
            currentUser = { ...currentUser, ...updatedUser };
            sessionStorage.setItem('user', JSON.stringify(currentUser));
            hasChanges = true;
        }

        // 3. Update password -> PATCH /api/users/me/password
        if (wantsPasswordChange) {
            const resPwd = await fetch('/api/users/me/password', {
                method: 'PATCH',
                headers: headers,
                body: JSON.stringify({
                    current_password: currentPassword,
                    new_password: newPassword
                })
            });

            if (!resPwd.ok) {
                throw new Error(await extractErrorMessage(resPwd, "Error al actualizar la contraseña. Verifica tu clave actual."));
            }
            hasChanges = true;
        }

        if (!hasChanges) {
            showAlert("No se detectaron cambios para guardar.", "success");
        } else {
            if (typeof window.updateNavbarUser === 'function') {
                window.updateNavbarUser(currentUser);
            }
            showAlert("Perfil actualizado con éxito.", "success");
            await loadProfileData(currentUser);
        }

    } catch (error) {
        console.error("Error saving profile:", error);
        showAlert(error.message, "error");
    } finally {
        btnSave.disabled = false;
        btnSave.innerHTML = "<span>Guardar Cambios</span>";
    }
}

function showAlert(message, type) {
    const alertBox = document.getElementById('profile-alert');
    if (!alertBox) return;

    alertBox.innerText = message;
    alertBox.classList.remove('hidden');

    if (type === "error") {
        alertBox.className = "mb-6 p-4 rounded-xl text-sm bg-red-50 border border-red-200 text-red-700 shadow-sm";
    } else {
        alertBox.className = "mb-6 p-4 rounded-xl text-sm bg-emerald-50 border border-emerald-200 text-emerald-700 shadow-sm";
    }

    setTimeout(() => {
        alertBox.classList.add('hidden');
    }, 4500);
}