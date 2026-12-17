/**
 * IO_moon - Login Controller (JWT + 2FA + Google OAuth)
 * File: js/index.js
 */

let pendingChallengeId = null;
let googleLoginPopup = null;

function setButtonLoading(isLoading) {
    const btnSubmit = document.getElementById('btn-login-submit');
    const btnSubmitText = document.getElementById('btn-login-text');
    if (!btnSubmit || !btnSubmitText) return;

    btnSubmit.disabled = isLoading;
    if (isLoading) {
        btnSubmitText.innerHTML = `
            <span class="inline-flex items-center gap-2">
                <svg class="animate-spin h-4 w-4 text-white" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                    <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
                    <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z"></path>
                </svg>
                Iniciando sesión...
            </span>
        `;
    } else {
        btnSubmitText.innerText = "Iniciar Sesión";
    }
}

function set2FAButtonLoading(isLoading) {
    const btn = document.getElementById('btn-2fa-login-submit');
    const text = document.getElementById('btn-2fa-login-text');
    if (!btn || !text) return;

    btn.disabled = isLoading;
    if (isLoading) {
        text.innerHTML = `
            <span class="inline-flex items-center gap-2">
                <svg class="animate-spin h-4 w-4 text-white" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                    <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle>
                    <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z"></path>
                </svg>
                Verificando código...
            </span>
        `;
    } else {
        text.innerText = "Verificar y Entrar";
    }
}

function showAlert(message, type = "error") {
    const alertBox = document.getElementById('login-alert');
    const alertText = document.getElementById('login-alert-text');
    if (!alertBox || !alertText) return;

    alertText.innerText = message;
    alertBox.classList.remove('hidden');
    alertBox.className = type === "error"
        ? "p-3 rounded-lg text-sm bg-red-50 border border-red-200 text-red-700"
        : "p-3 rounded-lg text-sm bg-emerald-50 border border-emerald-200 text-emerald-700";
}

function hideAlert() {
    const alertBox = document.getElementById('login-alert');
    if (alertBox) alertBox.classList.add('hidden');
}

function validateClientCredentials(email, password) {
    if (!email || email.trim().length === 0) {
        return { isValid: false, error: "El correo electrónico es obligatorio." };
    }
    if (!password || password.trim().length === 0) {
        return { isValid: false, error: "La contraseña es obligatoria." };
    }
    if (password.length < 8) {
        return { isValid: false, error: "La contraseña debe tener al menos 8 caracteres." };
    }
    return { isValid: true, error: null };
}

async function completeSessionWithToken(token) {
    sessionStorage.setItem('access_token', token);

    const userRes = await fetch('/api/users/me', {
        method: 'GET',
        headers: {
            'Authorization': `Bearer ${token}`,
            'Accept': 'application/json'
        }
    });

    if (!userRes.ok) {
        sessionStorage.removeItem('access_token');
        throw new Error("Login completado, pero no se pudo obtener el perfil del usuario (/api/users/me).");
    }

    const userData = await userRes.json();
    sessionStorage.setItem('user', JSON.stringify(userData));
    window.location.replace('dashboard.html');
}

function show2FAStep(challengeId) {
    pendingChallengeId = challengeId;

    const formLogin = document.getElementById('form-login');
    const box2FA = document.getElementById('box-2fa-verify');
    const inputCode = document.getElementById('login-2fa-code');

    hideAlert();
    if (formLogin) formLogin.classList.add('hidden');
    if (box2FA) box2FA.classList.remove('hidden');
    if (inputCode) {
        inputCode.value = '';
        inputCode.focus();
    }
}

function returnToLoginFrom2FA() {
    pendingChallengeId = null;

    const formLogin = document.getElementById('form-login');
    const box2FA = document.getElementById('box-2fa-verify');
    const inputCode = document.getElementById('login-2fa-code');

    hideAlert();
    if (inputCode) inputCode.value = '';
    if (box2FA) box2FA.classList.add('hidden');
    if (formLogin) formLogin.classList.remove('hidden');
}

async function submitLogin2FACode() {
    if (!pendingChallengeId) {
        showAlert("La sesión de verificación ha expirado. Inicia sesión de nuevo.", "error");
        returnToLoginFrom2FA();
        return;
    }

    const inputCode = document.getElementById('login-2fa-code');
    const cleanCode = (inputCode?.value || '').trim();

    if (!/^[0-9]{8}$/.test(cleanCode)) {
        showAlert("El código 2FA debe tener exactamente 8 dígitos numéricos.", "error");
        inputCode?.focus();
        return;
    }

    hideAlert();
    set2FAButtonLoading(true);

    try {
        const res = await fetch('/api/auth/2fa/verify', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Accept': 'application/json'
            },
            body: JSON.stringify({
                challenge_id: pendingChallengeId,
                code: cleanCode
            })
        });

        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            const msg = typeof err.detail === 'string'
                ? err.detail
                : `Código 2FA inválido o caducado (HTTP ${res.status}).`;
            throw new Error(msg);
        }

        const data = await res.json();
        if (!data.access_token) {
            throw new Error("El servidor no devolvió un token tras verificar el 2FA.");
        }

        await completeSessionWithToken(data.access_token);

    } catch (error) {
        console.error("Error verifying 2FA during login:", error);
        showAlert(error.message, "error");
    } finally {
        set2FAButtonLoading(false);
    }
}

function loginWithGoogle() {
    hideAlert();

    const width = 520;
    const height = 640;
    const left = Math.round(window.screenX + (window.outerWidth - width) / 2);
    const top = Math.round(window.screenY + (window.outerHeight - height) / 2);

    googleLoginPopup = window.open(
        '/api/auth/google/login',
        'io_moon_google_login',
        `width=${width},height=${height},left=${left},top=${top},resizable=yes,scrollbars=yes`
    );

    if (!googleLoginPopup || googleLoginPopup.closed) {
        googleLoginPopup = null;
        showAlert("El navegador bloqueó la ventana emergente de Google. Permite los popups para este sitio e inténtalo de nuevo.", "error");
    }
}

window.addEventListener('message', async (event) => {
    if (event.origin !== window.location.origin) return;
    if (!googleLoginPopup || event.source !== googleLoginPopup) return;

    const msg = event.data;
    if (!msg || msg.type !== 'google-auth-result') return;

    if (googleLoginPopup && !googleLoginPopup.closed) {
        googleLoginPopup.close();
    }
    googleLoginPopup = null;

    if (!msg.success) {
        const detail = msg.data?.detail || "No se pudo completar el inicio de sesión con Google.";
        showAlert(detail, "error");
        return;
    }

    const payload = msg.data || {};

    if (payload.requires_2fa && payload.challenge_id) {
        show2FAStep(payload.challenge_id);
        return;
    }

    if (!payload.access_token) {
        showAlert("El servidor no devolvió un token de acceso válido.", "error");
        return;
    }

    try {
        setButtonLoading(true);
        await completeSessionWithToken(payload.access_token);
    } catch (error) {
        console.error("Error completing Google session:", error);
        showAlert(error.message, "error");
    } finally {
        setButtonLoading(false);
    }
});

async function handleGoogleOAuthReturn() {
    const hashParams = new URLSearchParams(window.location.hash.replace(/^#/, ''));
    const queryParams = new URLSearchParams(window.location.search);

    const accessToken = hashParams.get('access_token') || queryParams.get('access_token');
    const challengeId = hashParams.get('challenge_id') || queryParams.get('challenge_id');
    const oauthError = hashParams.get('error') || queryParams.get('error') || queryParams.get('oauth_error');

    if (!accessToken && !challengeId && !oauthError) return;

    window.history.replaceState({}, document.title, window.location.pathname);

    if (oauthError) {
        const errorMessages = {
            email_not_registered: "Tu correo de Google no está registrado en IO_moon. Contacta con un administrador.",
            account_inactive: "Tu cuenta está desactivada. Contacta con un administrador.",
            email_not_verified: "Tu correo de Google no está verificado.",
            oauth_failed: "No se pudo completar el inicio de sesión con Google."
        };
        showAlert(errorMessages[oauthError] || decodeURIComponent(oauthError), "error");
        return;
    }

    if (challengeId) {
        show2FAStep(challengeId);
        return;
    }

    if (accessToken) {
        try {
            setButtonLoading(true);
            await completeSessionWithToken(accessToken);
        } catch (error) {
            console.error("Error processing Google OAuth callback:", error);
            showAlert(error.message, "error");
        } finally {
            setButtonLoading(false);
        }
    }
}

document.addEventListener('DOMContentLoaded', () => {
    handleGoogleOAuthReturn();

    const formLogin = document.getElementById('form-login');
    const inputUsername = document.getElementById('username');
    const inputPassword = document.getElementById('password');
    const btnTogglePassword = document.getElementById('btn-toggle-password');

    // 2FA step controls
    const input2FACode = document.getElementById('login-2fa-code');
    const btn2FASubmit = document.getElementById('btn-2fa-login-submit');
    const btn2FACancel = document.getElementById('btn-2fa-login-cancel');

    if (input2FACode) {
        input2FACode.addEventListener('input', (e) => {
            e.target.value = e.target.value.replace(/\D/g, '').slice(0, 8);
        });
        input2FACode.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') {
                e.preventDefault();
                submitLogin2FACode();
            }
        });
    }

    if (btn2FASubmit) {
        btn2FASubmit.addEventListener('click', submitLogin2FACode);
    }

    if (btn2FACancel) {
        btn2FACancel.addEventListener('click', returnToLoginFrom2FA);
    }

    const params = new URLSearchParams(window.location.search);
    if (params.get('registered') === '1') {
        const registeredEmail = params.get('email');
        if (registeredEmail && inputUsername) {
            inputUsername.value = registeredEmail;
        }
        showAlert("¡Cuenta creada correctamente! Introduce tu contraseña para iniciar sesión.", "info");
        window.history.replaceState({}, document.title, window.location.pathname);
    }
    if (params.get('deleted') === '1') {
        showAlert("Tu cuenta y tus datos han sido eliminados permanentemente.", "info");
        window.history.replaceState({}, document.title, window.location.pathname);
    }

    if (btnTogglePassword && inputPassword) {
        btnTogglePassword.addEventListener('click', () => {
            const isPassword = inputPassword.type === 'password';
            inputPassword.type = isPassword ? 'text' : 'password';
            btnTogglePassword.innerText = isPassword ? '🔒' : '👁️';
        });
    }

    if (formLogin) {
        formLogin.addEventListener('submit', async (e) => {
            e.preventDefault();

            const rawEmail = inputUsername ? inputUsername.value.trim() : '';
            const rawPassword = inputPassword ? inputPassword.value : '';

            const validation = validateClientCredentials(rawEmail, rawPassword);
            if (!validation.isValid) {
                showAlert(validation.error, "error");
                return;
            }

            hideAlert();
            setButtonLoading(true);

            try {
                const bodyParams = new URLSearchParams();
                bodyParams.append('username', rawEmail);
                bodyParams.append('password', rawPassword);

                const res = await fetch('/api/auth/login', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/x-www-form-urlencoded',
                        'Accept': 'application/json'
                    },
                    body: bodyParams.toString()
                });

                if (!res.ok) {
                    if (res.status === 502 || res.status === 503) {
                        throw new Error(`El servidor backend no está disponible (HTTP ${res.status}).`);
                    }
                    const err = await res.json().catch(() => ({}));
                    if (res.status === 401) {
                        throw new Error(err.detail || "Correo o contraseña incorrectos.");
                    } else if (res.status === 422) {
                        const errorMsg = Array.isArray(err.detail)
                            ? err.detail.map(d => `${d.loc ? d.loc.slice(-1) : 'campo'}: ${d.msg}`).join(', ')
                            : (err.detail || "Error en el formato de los datos enviados.");
                        throw new Error(`Validación fallida: ${errorMsg}`);
                    } else {
                        throw new Error(err.detail || `Error en la autenticación (HTTP ${res.status}).`);
                    }
                }

                const loginData = await res.json();

                if (loginData.requires_2fa && loginData.challenge_id) {
                    show2FAStep(loginData.challenge_id);
                    return;
                }

                if (!loginData.access_token) {
                    throw new Error("El servidor no devolvió un token de acceso válido.");
                }

                await completeSessionWithToken(loginData.access_token);

            } catch (error) {
                console.error("Login error:", error);
                showAlert(error.message, "error");
            } finally {
                setButtonLoading(false);
            }
        });
    }
});

(function () {
    const video = document.getElementById('bg-space-video');
    if (!video) return;

    const SPEED = 0.75;
    const DELAY_MS = 0;
    let restartTimer = null;

    video.loop = false;
    video.playbackRate = SPEED;

    const startPlayback = () => {
        video.playbackRate = SPEED;
        video.play().catch(() => {});
    };

    video.addEventListener('loadedmetadata', startPlayback);

    video.addEventListener('ended', () => {
        clearTimeout(restartTimer);
        restartTimer = setTimeout(() => {
            video.currentTime = 0;
            startPlayback();
        }, DELAY_MS);
    });

    if (video.readyState >= 1) {
        startPlayback();
    }
})();