/**
 * Frontend Session Guard (Validation via sessionStorage and Bearer Token)
 * File: js/auth_guard.js
 */

const INACTIVITY_LIMIT_MS = 60 * 60 * 1000; // 1 hour of inactivity
let inactivityTimer;

function resetInactivityTimer() {
    clearTimeout(inactivityTimer);
    inactivityTimer = setTimeout(() => {
        alert("Tu sesión ha expirado por inactividad.");
        globalLogout();
    }, INACTIVITY_LIMIT_MS);
}

['mousemove', 'keydown', 'click', 'scroll', 'touchstart'].forEach(eventName => {
    window.addEventListener(eventName, resetInactivityTimer, { passive: true });
});

/**
 * Validates session existence in sessionStorage and checks Administrator permissions.
 * @param {boolean} requireAdmin - If true, requires ADMIN role
 * @returns {Promise<object|null>} Authenticated user object
 */

async function verifyAccess(requireAdmin = false) {
    const token = sessionStorage.getItem('access_token');
    if (!token) {
        sessionStorage.clear();
        window.location.replace('index.html');
        return null;
    }

    let user = null;
    try {
        const res = await fetch('/api/users/me', {
            method: 'GET',
            headers: {
                'Authorization': `Bearer ${token}`,
                'Accept': 'application/json'
            }
        });

        if (res.status === 401 || res.status === 403) {
            sessionStorage.clear();
            window.location.replace('index.html');
            return null;
        }

        if (res.ok) {
            user = await res.json();
            sessionStorage.setItem('user', JSON.stringify(user));
        }
    } catch (err) {
        console.warn("Temporary backend connection failure.");
        try {
            user = JSON.parse(sessionStorage.getItem('user'));
        } catch (_) {
            user = null;
        }
    }

    if (!user) {
        sessionStorage.clear();
        window.location.replace('index.html');
        return null;
    }

    const role = String(user.role || '').toUpperCase();
    if (requireAdmin && role !== 'ADMIN') {
        alert("Acceso denegado: Se requieren permisos de Administrador.");
        window.location.replace('dashboard.html');
        return null;
    }

    return user;
}
function globalLogout() {
    sessionStorage.clear();
    localStorage.clear();
    window.location.replace('index.html');
}