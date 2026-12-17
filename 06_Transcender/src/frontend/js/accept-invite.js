/**
 * IO_moon - User Registration via Invitation Code
 * File: js/accept-invite.js
 */

document.addEventListener('DOMContentLoaded', () => {
    const params = new URLSearchParams(window.location.search);
    const codeParam = params.get('code') || params.get('invitation_code') || params.get('token');
    const emailParam = params.get('email');

    const inputCode = document.getElementById('accept-code');
    const inputEmail = document.getElementById('accept-email');
    const form = document.getElementById('form-accept-invite');

    if (codeParam && inputCode) {
        inputCode.value = codeParam.trim();
    }
    if (emailParam && inputEmail) {
        inputEmail.value = emailParam.trim();
    }

    if (form) {
        form.addEventListener('submit', completeInvitedRegistration);
    }
});

async function completeInvitedRegistration(event) {
    event.preventDefault();

    const invitationCode = document.getElementById('accept-code').value.trim();
    const email = document.getElementById('accept-email').value.trim();
    const fullName = document.getElementById('accept-fullname').value.trim();
    const password = document.getElementById('accept-password').value;
    const confirm = document.getElementById('accept-password-confirm').value;

    if (!invitationCode) {
        showInviteAlert("Debes introducir un código de invitación válido.", "error");
        return;
    }
    const fullNameError = window.validateFullName(fullName);
    if (fullNameError) {
        showInviteAlert(fullNameError, "error");
        return;
    }
    const passwordError = window.validateNewPassword(password);
    if (passwordError) {
        showInviteAlert(passwordError, "error");
        return;
    }
    if (password !== confirm) {
        showInviteAlert("Las contraseñas no coinciden.", "error");
        return;
    }

    const btn = document.getElementById('btn-accept-submit');
    btn.disabled = true;
    btn.innerText = "Creando cuenta...";

    try {
        const res = await fetch('/api/auth/register', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Accept': 'application/json'
            },
            body: JSON.stringify({
                email: email,
                full_name: fullName,
                password: password,
                invitation_code: invitationCode
            })
        });

        const data = await res.json().catch(() => ({}));

        if (!res.ok) {
            let msg = "No se pudo completar el registro.";
            if (typeof data.detail === 'string') {
                msg = data.detail;
            } else if (Array.isArray(data.detail)) {
                msg = data.detail.map(e => `${e.loc ? e.loc.slice(-1)[0] + ': ' : ''}${e.msg}`).join(' | ');
            }
            throw new Error(msg);
        }

        showInviteAlert("¡Cuenta creada correctamente! Redirigiendo al inicio de sesión...", "success");
        setTimeout(() => {
			window.location.replace(`index.html?registered=1&email=${encodeURIComponent(email)}`);
		}, 1500);

    } catch (error) {
        showInviteAlert(error.message, "error");
        btn.disabled = false;
        btn.innerText = "Crear Cuenta y Entrar";
    }
}

function showInviteAlert(message, type = "error") {
    const box = document.getElementById('invite-alert');
    if (!box) return;
    box.innerText = message;
    box.className = type === "error"
        ? "mb-4 p-3.5 rounded-xl text-xs font-medium bg-red-50 border border-red-200 text-red-700"
        : "mb-4 p-3.5 rounded-xl text-xs font-medium bg-emerald-50 border border-emerald-200 text-emerald-700";
    box.classList.remove('hidden');
}