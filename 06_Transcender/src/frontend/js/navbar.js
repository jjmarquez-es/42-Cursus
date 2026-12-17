/**
 * IO_moon - Global Header and Responsive Navigation Component
 * File: js/navbar.js
 */

function escapeHtmlNavbar(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

document.addEventListener('DOMContentLoaded', async () => {
    let user = null;

    if (typeof verifyAccess === 'function') {
        user = await verifyAccess();
    }
    if (!user) {
        try {
            user = JSON.parse(sessionStorage.getItem('user'));
        } catch {
            user = null;
        }
    }

    if (!user) return;

    // Unwrap if nested as { user: { ... } }
    if (user.user && typeof user.user === 'object') {
        user = user.user;
    }

    const headerContainer = document.getElementById('global-header') || document.querySelector('header');
    if (!headerContainer) return;

    const currentPath = window.location.pathname.split('/').pop() || 'dashboard.html';

    // Visibility matrix for the 4 roles: ADMIN, DOCUMENT_MANAGER, DOCUMENT_READER, USER
    const CHAT_ROLES = ['ADMIN', 'DOCUMENT_MANAGER', 'DOCUMENT_READER', 'USER'];
    const ADMIN_ROLES = ['ADMIN'];

    const currentRole = String(user?.role || 'USER').split('.').pop().toUpperCase();
    const isAdmin = currentRole === 'ADMIN';

    const navItems = [
        { name: 'Dashboard', href: 'dashboard.html', roles: null },
        { name: 'Chat IA', href: 'chat.html', roles: CHAT_ROLES },
        { name: 'Mi Perfil', href: 'profile.html', roles: null },
        { name: 'Configuración', href: 'setting.html', roles: ADMIN_ROLES },
        { name: 'Usuarios', href: 'users.html', roles: ADMIN_ROLES }
    ];

    const visibleItems = navItems.filter(
        item => !item.roles || item.roles.includes(currentRole)
    );

    // Desktop classes (md:)
    const desktopActive = "bg-indigo-700 text-white font-semibold shadow-inner border-b-2 border-emerald-400";
    const desktopInactive = "text-indigo-100 hover:text-white hover:bg-indigo-500/50 font-medium";

    const desktopLinksHTML = visibleItems.map(item => {
        const isActive = currentPath === item.href;
        const classes = isActive ? desktopActive : desktopInactive;
        const ariaAttr = isActive ? 'aria-current="page"' : '';
        return `
            <a href="${item.href}" ${ariaAttr} class="px-3 py-1.5 rounded-lg text-sm transition-all duration-150 ${classes}">
                ${escapeHtmlNavbar(item.name)}
            </a>
        `;
    }).join('');

    // Mobile dropdown menu classes (< md)
    const mobileActive = "bg-indigo-800 text-white font-semibold border-l-4 border-emerald-400";
    const mobileInactive = "text-indigo-100 hover:bg-indigo-600 hover:text-white font-medium";

    const mobileLinksHTML = visibleItems.map(item => {
        const isActive = currentPath === item.href;
        const classes = isActive ? mobileActive : mobileInactive;
        const ariaAttr = isActive ? 'aria-current="page"' : '';
        return `
            <a href="${item.href}" ${ariaAttr} class="block px-4 py-2.5 rounded-lg text-sm transition-colors ${classes}">
                ${escapeHtmlNavbar(item.name)}
            </a>
        `;
    }).join('');

    const displayName = escapeHtmlNavbar(user.full_name || user.username || user.email || 'Usuario');
    const roleBadge = escapeHtmlNavbar(currentRole || 'USER');

    headerContainer.className = "bg-indigo-600 text-white shadow-md w-full sticky top-0 z-40 shrink-0";
    headerContainer.innerHTML = `
        <div class="container mx-auto px-4 sm:px-6">
            <div class="flex justify-between items-center h-16">
                
                <!-- Brand and Role Badge -->
                <div class="flex items-center gap-3">
                    <a href="dashboard.html" class="text-xl sm:text-2xl font-black tracking-tight flex items-center gap-2.5 hover:opacity-95 transition">
                        <img src="assets/IO_moon.png" alt="Logo IO_moon" class="h-8 w-8 rounded-lg object-contain bg-indigo-700/60 p-0.5 border border-indigo-400/30 shadow-sm">
                        <span>IO_moon</span>
                    </a>
                    <span class="text-[11px] bg-indigo-500/50 text-indigo-100 px-2.5 py-0.5 rounded-full uppercase font-bold tracking-wider">
                        ${roleBadge}
                    </span>
                </div>

                <!-- Desktop Navigation (hidden on mobile) -->
                <nav id="main-nav" class="hidden md:flex items-center gap-2">
                    <span class="text-indigo-200 text-sm font-medium pr-3 border-r border-indigo-400/50">
                        Hola, <strong id="navbar-display-name-desktop">${displayName}</strong>
                    </span>

                    ${desktopLinksHTML}

                    <button type="button" onclick="globalLogout()" class="ml-2 px-3 py-1.5 text-sm font-medium text-red-200 hover:text-white hover:bg-red-600/80 rounded-lg transition-colors flex items-center gap-1">
                        Cerrar Sesión 
                    </button>
                </nav>

                <!-- Mobile Hamburger Button (hidden on desktop) -->
                <div class="flex items-center md:hidden">
                    <button type="button" id="mobile-menu-btn" aria-expanded="false" aria-controls="mobile-menu"
                        class="inline-flex items-center justify-center p-2 rounded-lg text-indigo-100 hover:text-white hover:bg-indigo-500/60 focus:outline-none focus:ring-2 focus:ring-inset focus:ring-white transition">
                        <span class="sr-only">Abrir menú principal</span>
                        <svg id="icon-menu-open" class="block h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 12h16M4 18h16" />
                        </svg>
                        <svg id="icon-menu-close" class="hidden h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
                        </svg>
                    </button>
                </div>
            </div>
        </div>

        <!-- Mobile Dropdown Menu -->
        <div id="mobile-menu" class="hidden md:hidden bg-indigo-700 border-t border-indigo-500/40 px-4 pt-3 pb-4 space-y-1.5 shadow-inner">
            <div class="px-4 py-2 text-xs text-indigo-200 border-b border-indigo-600/80 mb-2 flex items-center justify-between">
                <span>Conectado como <strong id="navbar-display-name-mobile">${displayName}</strong></span>
                <span class="font-bold uppercase">${roleBadge}</span>
            </div>

            ${mobileLinksHTML}

            <div class="pt-2 mt-2 border-t border-indigo-600/80">
                <button type="button" onclick="globalLogout()" class="w-full text-left px-4 py-2.5 rounded-lg text-sm font-medium text-red-200 hover:text-white hover:bg-red-600/80 transition-colors flex items-center justify-between">
                    <span>Cerrar Sesión</span>
                </button>
            </div>
        </div>
    `;

    // Mobile menu toggle logic
    const mobileBtn = document.getElementById('mobile-menu-btn');
    const mobileMenu = document.getElementById('mobile-menu');
    const iconOpen = document.getElementById('icon-menu-open');
    const iconClose = document.getElementById('icon-menu-close');

    if (mobileBtn && mobileMenu) {
        mobileBtn.addEventListener('click', () => {
            const isHidden = mobileMenu.classList.contains('hidden');
            mobileMenu.classList.toggle('hidden');
            mobileBtn.setAttribute('aria-expanded', String(isHidden));
            iconOpen.classList.toggle('hidden');
            iconClose.classList.toggle('hidden');
        });
    }
});

window.updateNavbarUser = function(userObj) {
    const user = (userObj?.user && typeof userObj.user === 'object') ? userObj.user : userObj;
    const rawName = user?.full_name || user?.name || user?.username || user?.email || 'Usuario';
    const desktopEl = document.getElementById('navbar-display-name-desktop');
    const mobileEl = document.getElementById('navbar-display-name-mobile');
    if (desktopEl) desktopEl.textContent = rawName;
    if (mobileEl) mobileEl.textContent = rawName;
};

async function globalLogout() {
    try {
        const token = sessionStorage.getItem('access_token');
        await fetch('/api/auth/logout', {
            method: 'POST',
            headers: token ? { 'Authorization': `Bearer ${token}` } : {}
        });
    } catch (err) {
        console.error(err);
    }
    sessionStorage.clear();
    window.location.replace('index.html');
}