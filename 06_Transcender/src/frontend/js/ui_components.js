/**
 * IO_moon - Custom Design System (10 Reusable Components)
 * File: js/ui_components.js
 */

(function (global) {
    const SVG_NS = 'http://www.w3.org/2000/svg';

    // ------------------------------------------------------------------------
    // 1. UI.Icon — Unified SVG icon catalog
    // ------------------------------------------------------------------------
    const ICON_PATHS = {
        shield: 'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z',
        check: 'M5 13l4 4L19 7',
        alert: 'M12 9v2m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z',
        close: 'M6 18L18 6M6 6l12 12',
        upload: 'M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12',
        user: 'M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z',
        copy: 'M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z',
        refresh: 'M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15',
    };

    function Icon(name, className = 'w-5 h-5') {
        const svg = document.createElementNS(SVG_NS, 'svg');
        svg.setAttribute('viewBox', '0 0 24 24');
        svg.setAttribute('fill', 'none');
        svg.setAttribute('stroke', 'currentColor');
        svg.setAttribute('aria-hidden', 'true');
        svg.setAttribute('class', className);

        const path = document.createElementNS(SVG_NS, 'path');
        path.setAttribute('stroke-linecap', 'round');
        path.setAttribute('stroke-linejoin', 'round');
        path.setAttribute('stroke-width', '2');
        path.setAttribute('d', ICON_PATHS[name] || ICON_PATHS.shield);

        svg.appendChild(path);
        return svg;
    }

    // ------------------------------------------------------------------------
    // 2. UI.Badge — Status and role labels
    // Variants: 'success' | 'danger' | 'warning' | 'info' | 'neutral'
    // ------------------------------------------------------------------------
    const BADGE_VARIANTS = {
        success: 'bg-emerald-100 text-emerald-800',
        danger: 'bg-red-100 text-red-800',
        warning: 'bg-amber-100 text-amber-800',
        info: 'bg-indigo-50 text-indigo-700',
        neutral: 'bg-gray-100 text-gray-700',
    };

    function Badge(text, variant = 'neutral', pill = true) {
        const span = document.createElement('span');
        const radius = pill ? 'rounded-full' : 'rounded';
        span.className = `inline-flex items-center px-2.5 py-0.5 text-xs font-semibold ${radius} ${BADGE_VARIANTS[variant] || BADGE_VARIANTS.neutral}`;
        span.textContent = text;
        return span;
    }

    // ------------------------------------------------------------------------
    // 3. UI.Spinner — Loading indicator
    // Sizes: 'sm' | 'md' | 'lg'
    // ------------------------------------------------------------------------
    function Spinner({ size = 'md', text = '' } = {}) {
        const sizes = { sm: 'h-4 w-4', md: 'h-6 w-6', lg: 'h-8 w-8' };
        const wrapper = document.createElement('div');
        wrapper.className = 'inline-flex items-center gap-2';

        const ring = document.createElement('span');
        ring.className = `animate-spin rounded-full border-2 border-emerald-600 border-t-transparent ${sizes[size] || sizes.md}`;
        ring.setAttribute('role', 'status');
        wrapper.appendChild(ring);

        if (text) {
            const label = document.createElement('span');
            label.className = 'text-sm text-gray-600';
            label.textContent = text;
            wrapper.appendChild(label);
        }
        return wrapper;
    }

    // ------------------------------------------------------------------------
    // 4. UI.Button — Button with variants, icon, and loading state
    // Variants: 'primary' | 'accent' | 'secondary' | 'danger' | 'ghost'
    // ------------------------------------------------------------------------
    const BTN_VARIANTS = {
        primary: 'bg-indigo-600 hover:bg-indigo-700 text-white shadow-sm',
        accent: 'bg-emerald-600 hover:bg-emerald-700 text-white shadow-sm',
        secondary: 'bg-white hover:bg-gray-50 text-gray-700 border border-gray-300',
        danger: 'bg-red-600 hover:bg-red-700 text-white shadow-sm',
        ghost: 'bg-transparent hover:bg-gray-100 text-gray-700',
    };

    function Button({
        label,
        variant = 'primary',
        size = 'md',
        type = 'button',
        icon = null,
        loading = false,
        disabled = false,
        onClick = null,
    } = {}) {
        const sizes = {
            sm: 'px-3 py-1.5 text-xs',
            md: 'px-4 py-2.5 text-sm',
            lg: 'px-6 py-3 text-base',
        };
        const btn = document.createElement('button');
        btn.type = type;
        btn.disabled = disabled || loading;
        btn.className = `inline-flex items-center justify-center gap-2 font-semibold rounded-lg transition-colors disabled:opacity-60 disabled:cursor-not-allowed ${sizes[size] || sizes.md} ${BTN_VARIANTS[variant] || BTN_VARIANTS.primary}`;

        if (loading) {
            btn.appendChild(Spinner({ size: 'sm' }));
        } else if (icon) {
            btn.appendChild(Icon(icon, 'w-4 h-4'));
        }

        const span = document.createElement('span');
        span.textContent = label || '';
        btn.appendChild(span);

        if (typeof onClick === 'function') btn.addEventListener('click', onClick);
        return btn;
    }

    // ------------------------------------------------------------------------
    // 5. UI.Alert — Reusable notification banner
    // Variants: 'success' | 'error' | 'warning' | 'info'
    // ------------------------------------------------------------------------
    const ALERT_VARIANTS = {
        success: 'bg-emerald-50 border-emerald-200 text-emerald-800',
        error: 'bg-red-50 border-red-200 text-red-700',
        warning: 'bg-amber-50 border-amber-200 text-amber-800',
        info: 'bg-indigo-50 border-indigo-200 text-indigo-800',
    };

    function Alert(container, message, variant = 'success', { autoHideMs = 5000 } = {}) {
        const el = typeof container === 'string' ? document.getElementById(container) : container;
        if (!el) return;

        el.textContent = message;
        el.setAttribute('role', variant === 'error' ? 'alert' : 'status');
        el.className = `mb-6 p-4 rounded-xl text-sm border shadow-sm ${ALERT_VARIANTS[variant] || ALERT_VARIANTS.info}`;
        el.classList.remove('hidden');

        if (el._hideTimer) clearTimeout(el._hideTimer);
        if (autoHideMs > 0) {
            el._hideTimer = setTimeout(() => el.classList.add('hidden'), autoHideMs);
        }
    }

    // ------------------------------------------------------------------------
    // 6. UI.Card — Section container with header, badge, and body
    // ------------------------------------------------------------------------
    function Card({ title = '', subtitle = '', badge = null, content = null } = {}) {
        const card = document.createElement('div');
        card.className = 'bg-white rounded-xl shadow-sm border border-gray-200 p-6 md:p-8 w-full';

        if (title || subtitle || badge) {
            const header = document.createElement('div');
            header.className = 'flex items-center justify-between border-b border-gray-100 pb-4 mb-6 gap-4';

            const left = document.createElement('div');
            if (title) {
                const h3 = document.createElement('h3');
                h3.className = 'text-xl font-bold text-gray-800';
                h3.textContent = title;
                left.appendChild(h3);
            }
            if (subtitle) {
                const p = document.createElement('p');
                p.className = 'text-sm text-gray-500 mt-1';
                p.textContent = subtitle;
                left.appendChild(p);
            }
            header.appendChild(left);
            if (badge) header.appendChild(badge);
            card.appendChild(header);
        }

        if (content instanceof Node) {
            card.appendChild(content);
        } else if (typeof content === 'string') {
            const p = document.createElement('p');
            p.className = 'text-sm text-gray-700';
            p.textContent = content;
            card.appendChild(p);
        }
        return card;
    }

    // ------------------------------------------------------------------------
    // 7. UI.InputField — Accessible form field (label + input/select)
    // ------------------------------------------------------------------------
    function InputField({
        id,
        label,
        type = 'text',
        value = '',
        placeholder = '',
        required = false,
        hint = '',
        error = '',
    } = {}) {
        const group = document.createElement('div');

        const lbl = document.createElement('label');
        lbl.htmlFor = id;
        lbl.className = 'block text-xs font-semibold text-gray-600 uppercase mb-1';
        lbl.textContent = label;
        group.appendChild(lbl);

        const input = document.createElement('input');
        input.id = id;
        input.type = type;
        input.value = value;
        input.placeholder = placeholder;
        input.required = required;
        input.className = `w-full bg-gray-50 border rounded-lg p-2.5 text-sm focus:outline-none focus:ring-2 ${
            error
                ? 'border-red-400 focus:ring-red-200'
                : 'border-gray-300 focus:border-indigo-500 focus:ring-indigo-200'
        }`;
        group.appendChild(input);

        if (error || hint) {
            const note = document.createElement('p');
            note.className = `text-xs mt-1 ${error ? 'text-red-600' : 'text-gray-400'}`;
            note.textContent = error || hint;
            group.appendChild(note);
        }
        return group;
    }

    // ------------------------------------------------------------------------
    // 8. UI.Modal — Accessible modal window with Escape key close
    // Sizes: 'sm' | 'md' | 'lg'
    // ------------------------------------------------------------------------
    function Modal({ title = '', body = null, footer = null, size = 'md', onClose = null } = {}) {
        const sizes = { sm: 'max-w-sm', md: 'max-w-lg', lg: 'max-w-3xl' };
        const overlay = document.createElement('div');
        overlay.className = 'fixed inset-0 bg-slate-900/60 backdrop-blur-sm flex justify-center items-center z-50 p-4';
        overlay.setAttribute('role', 'dialog');
        overlay.setAttribute('aria-modal', 'true');

        const dialog = document.createElement('div');
        dialog.className = `bg-white rounded-2xl shadow-2xl border border-gray-200 w-full ${sizes[size] || sizes.md} overflow-hidden`;

        const close = () => {
            document.removeEventListener('keydown', onKeyDown);
            overlay.remove();
            document.body.classList.remove('overflow-hidden');
            if (typeof onClose === 'function') onClose();
        };
        const onKeyDown = (e) => { if (e.key === 'Escape') close(); };
        document.addEventListener('keydown', onKeyDown);

        const header = document.createElement('div');
        header.className = 'flex items-center justify-between px-6 py-4 bg-slate-50 border-b border-gray-200';
        const h3 = document.createElement('h3');
        h3.className = 'text-lg font-bold text-gray-900';
        h3.textContent = title;
        const closeBtn = document.createElement('button');
        closeBtn.type = 'button';
        closeBtn.setAttribute('aria-label', 'Cerrar modal');
        closeBtn.className = 'text-gray-400 hover:text-gray-600 p-1';
        closeBtn.appendChild(Icon('close', 'w-5 h-5'));
        closeBtn.addEventListener('click', close);
        header.append(h3, closeBtn);
        dialog.appendChild(header);

        const bodyWrap = document.createElement('div');
        bodyWrap.className = 'p-6';
        if (body instanceof Node) bodyWrap.appendChild(body);
        else if (typeof body === 'string') bodyWrap.textContent = body;
        dialog.appendChild(bodyWrap);

        if (footer instanceof Node) {
            const footWrap = document.createElement('div');
            footWrap.className = 'px-6 py-4 border-t border-gray-100 flex justify-end gap-3';
            footWrap.appendChild(footer);
            dialog.appendChild(footWrap);
        }

        overlay.appendChild(dialog);
        document.body.classList.add('overflow-hidden');
        document.body.appendChild(overlay);
        return { overlay, close };
    }

    // ------------------------------------------------------------------------
    // 9. UI.EmptyState — Empty state for lists and tables
    // ------------------------------------------------------------------------
    function EmptyState({ title = 'Sin registros', subtitle = '', icon = 'shield' } = {}) {
        const box = document.createElement('div');
        box.className = 'flex flex-col items-center justify-center py-8 px-4 text-center';
        box.appendChild(Icon(icon, 'w-10 h-10 text-gray-300 mb-3'));

        const t = document.createElement('p');
        t.className = 'text-sm font-semibold text-gray-700';
        t.textContent = title;
        box.appendChild(t);

        if (subtitle) {
            const s = document.createElement('p');
            s.className = 'text-xs text-gray-500 mt-1';
            s.textContent = subtitle;
            box.appendChild(s);
        }
        return box;
    }

    // ------------------------------------------------------------------------
    // 10. UI.DataTable — Reusable responsive table
    // ------------------------------------------------------------------------
    function DataTable({ columns = [], rows = [], emptyMessage = 'No hay datos disponibles.' } = {}) {
        const wrapper = document.createElement('div');
        wrapper.className = 'overflow-x-auto border border-gray-200 rounded-xl shadow-sm w-full';

        const table = document.createElement('table');
        table.className = 'min-w-full divide-y divide-gray-200';

        const thead = document.createElement('thead');
        thead.className = 'bg-gray-50';
        const headRow = document.createElement('tr');
        columns.forEach((col) => {
            const th = document.createElement('th');
            th.className = 'px-6 py-3 text-left text-xs font-semibold text-gray-500 uppercase';
            th.textContent = col.label;
            headRow.appendChild(th);
        });
        thead.appendChild(headRow);
        table.appendChild(thead);

        const tbody = document.createElement('tbody');
        tbody.className = 'bg-white divide-y divide-gray-200';

        if (!rows.length) {
            const tr = document.createElement('tr');
            const td = document.createElement('td');
            td.colSpan = Math.max(columns.length, 1);
            td.appendChild(EmptyState({ title: emptyMessage }));
            tr.appendChild(td);
            tbody.appendChild(tr);
        } else {
            rows.forEach((row) => {
                const tr = document.createElement('tr');
                tr.className = 'hover:bg-slate-50 transition-colors';
                columns.forEach((col) => {
                    const td = document.createElement('td');
                    td.className = 'px-6 py-4 whitespace-nowrap text-sm text-gray-700';
                    const val = typeof col.render === 'function' ? col.render(row) : row[col.key];
                    if (val instanceof Node) td.appendChild(val);
                    else td.textContent = val ?? '—';
                    tr.appendChild(td);
                });
                tbody.appendChild(tr);
            });
        }

        table.appendChild(tbody);
        wrapper.appendChild(table);
        return wrapper;
    }

    global.UI = {
        Icon,
        Badge,
        Spinner,
        Button,
        Alert,
        Card,
        InputField,
        Modal,
        EmptyState,
        DataTable,
    };
})(window);

// =========================================================================
// 11. SHARED UPLOAD FILE VALIDATION (Dashboard and Setting)
// =========================================================================
(function () {
    const MAX_FILE_SIZE_MB = 10;
    const MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024;

    const ALLOWED_EXTENSIONS = /\.(pdf|jpe?g|png|webp|tiff?|csv|xlsx|xls|ods|docx|doc|odt|rtf|txt|xml|json)$/i;

    const ALLOWED_MIME_TYPES = new Set([
        "application/pdf",
        "image/jpeg",
        "image/png",
        "image/webp",
        "image/tiff",
        "text/csv",
        "application/csv",
        "application/vnd.ms-excel",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.oasis.opendocument.spreadsheet",
        "application/msword",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.oasis.opendocument.text",
        "application/rtf",
        "text/rtf",
        "text/plain",
        "application/xml",
        "text/xml",
        "application/json",
        "application/octet-stream"
    ]);

    function validateUploadFile(file) {
        if (!file) return "No se ha seleccionado ningún archivo.";
        if (file.size === 0) return `El archivo "${file.name}" está vacío.`;
        if (file.size > MAX_FILE_SIZE_BYTES) {
            return `El archivo "${file.name}" supera el límite de ${MAX_FILE_SIZE_MB} MB.`;
        }
        if (!ALLOWED_EXTENSIONS.test(file.name)) {
            return `Formato no permitido en "${file.name}". Aceptados: PDF, imágenes, CSV, Excel, Word, ODT, TXT, RTF, XML o JSON.`;
        }
        if (file.type && !ALLOWED_MIME_TYPES.has(file.type)) {
            return `Tipo MIME no permitido (${file.type}) en "${file.name}".`;
        }
        return null;
    }

    window.validateUploadFile = validateUploadFile;
})();

// =========================================================================
// 12. SHARED USER DOMAIN VALIDATION (Password Policy & Full Name)
// =========================================================================
(function () {
    const PASSWORD_MIN_LENGTH = 8;
    const PASSWORD_MAX_LENGTH = 128;
    const FULL_NAME_MAX_LENGTH = 255;

    // Matches Python's string.ascii_uppercase, ascii_lowercase, digits, and punctuation
    const REQUIRED_PASSWORD_GROUPS = [
        { regex: /[A-Z]/, requirement: "una letra mayúscula (A-Z)" },
        { regex: /[a-z]/, requirement: "una letra minúscula (a-z)" },
        { regex: /[0-9]/, requirement: "un número (0-9)" },
        { regex: /[!"#$%&'()*+,\-./:;<=>?@[\\\]^_`{|}~]/, requirement: "un símbolo ASCII" },
    ];

    /**
     * Validate a newly chosen password without modifying it.
     * Returns null when valid, or an error message string otherwise.
     */
    function validateNewPassword(password) {
        const value = typeof password === "string" ? password : "";

        if (value.length < PASSWORD_MIN_LENGTH || value.length > PASSWORD_MAX_LENGTH) {
            return `La contraseña debe tener entre ${PASSWORD_MIN_LENGTH} y ${PASSWORD_MAX_LENGTH} caracteres.`;
        }

        for (const group of REQUIRED_PASSWORD_GROUPS) {
            if (!group.regex.test(value)) {
                return `La contraseña debe incluir al menos ${group.requirement}.`;
            }
        }

        return null;
    }

    /**
     * Validate a trimmed full name against the database VARCHAR(255) limit.
     * Returns null when valid, or an error message string otherwise.
     */
    function validateFullName(fullName) {
        const value = typeof fullName === "string" ? fullName.trim() : "";

        if (!value) {
            return "El nombre completo es obligatorio.";
        }
        if (value.length > FULL_NAME_MAX_LENGTH) {
            return `El nombre completo no puede superar los ${FULL_NAME_MAX_LENGTH} caracteres.`;
        }

        return null;
    }

    window.PASSWORD_MIN_LENGTH = PASSWORD_MIN_LENGTH;
    window.PASSWORD_MAX_LENGTH = PASSWORD_MAX_LENGTH;
    window.FULL_NAME_MAX_LENGTH = FULL_NAME_MAX_LENGTH;
    window.validateNewPassword = validateNewPassword;
    window.validateFullName = validateFullName;
})();