/**
 * IO_moon - Global Footer Component
 * File: frontend/js/footer.js
 */

document.addEventListener('DOMContentLoaded', () => {
    const footerContainer = document.getElementById('global-footer') || document.querySelector('footer');
    if (!footerContainer) return;

    const currentPath = window.location.pathname.split('/').pop() || 'index.html';
    const currentYear = new Date().getFullYear();

    const legalLinks = [
        { name: 'Terms of Service', href: 'terms.html' },
        { name: 'Privacy Policy', href: 'privacy.html' }
    ];

    const linksHTML = legalLinks
        .map((link, index) => {
            const isActive = currentPath === link.href;
            const classes = isActive
                ? 'text-emerald-400 font-semibold underline underline-offset-4'
                : 'text-gray-400 hover:text-white transition-colors';
            const ariaAttr = isActive ? 'aria-current="page"' : '';
            const separator = index < legalLinks.length - 1
                ? '<span class="hidden sm:inline text-gray-700" aria-hidden="true">|</span>'
                : '';

            return `
                <a href="/${link.href}" ${ariaAttr} class="${classes} focus:outline-none focus:ring-2 focus:ring-emerald-400 rounded px-1">
                    ${link.name}
                </a>
                ${separator}
            `;
        })
        .join('');

    footerContainer.className = 'bg-gray-900 text-gray-400 border-t border-gray-800 mt-auto w-full';
    footerContainer.setAttribute('role', 'contentinfo');
    footerContainer.innerHTML = `
        <div class="container mx-auto px-4 sm:px-6 py-6 sm:py-8">
            <div class="flex flex-col md:flex-row justify-between items-center gap-4">
                
                <!-- Brand and Copyright -->
                <div class="flex items-center gap-3 text-xs sm:text-sm">
                    <span class="bg-indigo-700 px-2 py-0.5 rounded-md text-emerald-400 font-mono text-xs border border-indigo-400/30">IO</span>
                    <span>&copy; ${currentYear} <strong class="text-gray-200 font-semibold">IO_moon</strong>. Plataforma de Gestión Documental.</span>
                </div>

                <!-- Legal Links -->
                <nav aria-label="Enlaces legales" class="flex flex-col sm:flex-row items-center gap-2 sm:gap-4 text-xs sm:text-sm">
                    ${linksHTML}
                </nav>

            </div>
        </div>
    `;
});