/**
 * IO_moon - Main Dashboard Controller
 * File: js/dashboard.js
 */

const UUID_REGEX = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const ISO_DATE_REGEX = /^\d{4}-\d{2}-\d{2}$/;
const DOCUMENT_WRITE_ROLES = new Set(["ADMIN", "DOCUMENT_MANAGER"]);
const DOCUMENT_UPLOAD_ROLES = new Set(["ADMIN", "DOCUMENT_MANAGER", "USER"]);
const BUSINESS_READ_ROLES = new Set(["ADMIN", "DOCUMENT_MANAGER", "DOCUMENT_READER"]);
let dashboardUserRole = "USER";

function normalizeUserRole(userObj) {
    const raw = userObj?.user?.role ?? userObj?.role ?? "USER";
    return String(raw).split(".").pop().toUpperCase();
}

function canWriteDocuments() {
    return DOCUMENT_WRITE_ROLES.has(dashboardUserRole);
}

function canUploadDocuments() {
    return DOCUMENT_UPLOAD_ROLES.has(dashboardUserRole);
}

function canReadBusinessRecords() {
    return BUSINESS_READ_ROLES.has(dashboardUserRole);
}

function applyDashboardRoleVisibility() {
    const isWriter = canWriteDocuments();
    const isUploader = canUploadDocuments();
    const isBusinessReader = canReadBusinessRecords();

    // Ingestion card: ADMIN, DOCUMENT_MANAGER, and USER (upload-only for USER)
    const ingestionCard = document.getElementById("card-action-ingestion");
    if (ingestionCard) {
        ingestionCard.classList.toggle("hidden", !isUploader);
        if (isUploader && !isWriter) {
            const cardDesc = ingestionCard.querySelector("p");
            if (cardDesc) {
                cardDesc.textContent = "Sube archivos originales o haz una foto para almacenarlos de forma segura";
            }
            const modalSubtitle = document.querySelector("#modal-unified-ingestion [data-drag-handle] p");
            if (modalSubtitle) {
                modalSubtitle.textContent = "Sube uno o varios documentos originales o captura una foto";
            }
            const dropHint = document.querySelector("#drop-zone-unified p.text-sm");
            if (dropHint) {
                dropHint.textContent = "Validación de formato, análisis antivirus ClamAV y almacenamiento cifrado";
            }
        }
    }

    // Invoices and Delivery Notes cards: ADMIN, DOCUMENT_MANAGER, DOCUMENT_READER (hidden for USER)
    ["card-action-invoices", "card-action-delivery-notes"].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.classList.toggle("hidden", !isBusinessReader);
    });

    // Export card and manual creation buttons: ADMIN and DOCUMENT_MANAGER only
    ["card-action-export", "btn-new-invoice", "btn-new-delivery-note"].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.classList.toggle("hidden", !isWriter);
    });

    // Adjust management modal subtitles for read-only business readers (DOCUMENT_READER)
    if (!isWriter && isBusinessReader) {
        const invoicesSubtitle = document.querySelector("#modal-invoice-management [data-drag-handle] p");
        if (invoicesSubtitle) {
            invoicesSubtitle.textContent = "Consulta de facturas registradas en el sistema (modo lectura)";
        }
        const notesSubtitle = document.querySelector("#modal-delivery-note-management [data-drag-handle] p");
        if (notesSubtitle) {
            notesSubtitle.textContent = "Consulta de albaranes registrados en el sistema (modo lectura)";
        }
    }
}

function refreshDashboardViews({
    documents = true,
    resetDocuments = false,
    invoices = false,
    resetInvoices = false,
    deliveryNotes = false,
    resetDeliveryNotes = false,
    exportPreview = false
} = {}) {
    if (documents) {
        loadDocumentsList(resetDocuments);
    }

    if (canReadBusinessRecords()) {
        const invModal = document.getElementById("modal-invoice-management");
        if (invoices || (invModal && !invModal.classList.contains("hidden"))) {
            loadInvoicesList(resetInvoices);
        }

        const noteModal = document.getElementById("modal-delivery-note-management");
        if (deliveryNotes || (noteModal && !noteModal.classList.contains("hidden"))) {
            loadDeliveryNotesList(resetDeliveryNotes);
        }
    }

    if (exportPreview && canWriteDocuments()) {
        const exportModal = document.getElementById("modal-export");
        if (exportModal && !exportModal.classList.contains("hidden")) {
            loadExportPreview();
        }
    }
}

function validateAmounts(base, pct, vat, total) {
    if ([base, pct, vat, total].some(v => isNaN(v) || v < 0)) {
        return "Los importes y el porcentaje de IVA deben ser números iguales o mayores que 0.";
    }
    if (pct > 100) {
        return "El porcentaje de IVA no puede superar el 100%.";
    }
    return null;
}

function validateDateRange(start, end, label = "El rango de fechas") {
    if (start && !ISO_DATE_REGEX.test(start)) return `${label}: fecha de inicio inválida.`;
    if (end && !ISO_DATE_REGEX.test(end)) return `${label}: fecha de fin inválida.`;
    if (start && end && start > end) return `${label}: la fecha inicial no puede ser posterior a la final.`;
    return null;
}

function escapeHtml(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function getAuthHeaders(contentType = 'application/json') {
    const token = sessionStorage.getItem('access_token');
    const headers = { 'Accept': 'application/json' };
    if (contentType) headers['Content-Type'] = contentType;
    if (token) headers['Authorization'] = `Bearer ${token}`;
    return headers;
}

function normalizeIsoDate(rawDate) {
    if (!rawDate || typeof rawDate !== "string") return null;
    const cleaned = rawDate.trim();
    if (!cleaned) return null;

    const match = cleaned.match(/^(\d{1,2})[\/\-](\d{1,2})[\/\-](\d{4})$/);
    if (match) {
        return `${match[3]}-${match[2].padStart(2, "0")}-${match[1].padStart(2, "0")}`;
    }
    return cleaned;
}

function textOrNull(val) {
    const cleaned = String(val ?? "").trim();
    return cleaned.length > 0 ? cleaned : null;
}

function parseReferenceList(val) {
    if (Array.isArray(val)) {
        return val.map(v => String(v).trim()).filter(Boolean);
    }
    return String(val ?? "")
        .split(",")
        .map(s => s.trim())
        .filter(Boolean);
}

const knownCompanyIds = new Set();

function registerKnownCompany(uuid) {
    if (uuid) knownCompanyIds.add(uuid);
}

function updateCompaniesDatalist() {
    const dl = document.getElementById("known-company-uuids");
    if (!dl) return;
    dl.innerHTML = Array.from(knownCompanyIds)
        .map(id => `<option value="${escapeHtml(id)}"></option>`)
        .join("");
}

async function documentDuplicateExists(documentNumber) {
    if (!documentNumber || documentNumber === "S/N") return false;
    try {
        const params = new URLSearchParams({
            search_term: documentNumber,
            status: "COMPLETED",
            limit: "50"
        });
        const res = await fetch(`/api/documents?${params.toString()}`, {
            headers: getAuthHeaders()
        });
        if (!res.ok) return false;

        const data = await res.json();
        const items = Array.isArray(data) ? data : (data.items || []);
        const targetRef = documentNumber.trim().toLowerCase();

        return items.some(
            doc => String(doc.reference || "").trim().toLowerCase() === targetRef
        );
    } catch {
        return false;
    }
}

function buildSavePayload(source) {
    const baseRaw = parseFloat(source.base_imponible ?? source.document_base_amount);
    const vatRaw = parseFloat(source.iva_total ?? source.vat_amount);
    const vatPctRaw = parseFloat(source.iva_pct ?? source.vat_percentage);
    const totalRaw = parseFloat(source.importe_total ?? source.total);
    const typeRaw = (source.tipo_documento || source.document_type || "INVOICE").toUpperCase().trim();

    const typeMap = {
        "FACTURA": "INVOICE",
        "INVOICE": "INVOICE",
        "ALBARAN": "DELIVERY_NOTE",
        "ALBARÁN": "DELIVERY_NOTE",
        "DELIVERY_NOTE": "DELIVERY_NOTE"
    };

    const documentType = typeMap[typeRaw] || "INVOICE";
    const baseVal = isNaN(baseRaw) ? 0.0 : Math.max(0, baseRaw);
    const vatVal = isNaN(vatRaw) ? 0.0 : Math.max(0, vatRaw);
    const totalVal = isNaN(totalRaw) ? 0.0 : Math.max(0, totalRaw);
    const vatPct = !isNaN(vatPctRaw)
        ? Math.min(100, Math.max(0, vatPctRaw))
        : (baseVal > 0 ? Math.min(100, Math.max(0, Number(((vatVal / baseVal) * 100).toFixed(2)))) : 21.0);

    const basePayload = {
        document_type: documentType,
        document_id: (source.numero_documento || source.document_id || "S/N").toString().trim() || "S/N",
        emitter_cif: (source.emisor_cif || source.emitter_cif || "DESCONOCIDO").toString().trim() || "DESCONOCIDO",
        emitter_name: (source.emisor_nombre || source.emitter_name || "Desconocido").toString().trim() || "Desconocido",
        receiver_cif: (source.receptor_cif || source.receiver_cif || "DESCONOCIDO").toString().trim() || "DESCONOCIDO",
        receiver_name: (source.receptor_nombre || source.receiver_name || "Desconocido").toString().trim() || "Desconocido",
        document_date: normalizeIsoDate(source.fecha_emision || source.document_date) || new Date().toISOString().split('T')[0],
        document_base_amount: baseVal,
        vat_percentage: vatPct,
        vat_amount: vatVal,
        total: totalVal
    };

    if (documentType === "DELIVERY_NOTE") {
        return basePayload;
    }

    return {
        ...basePayload,
        description: textOrNull(source.description),
        operation_date: normalizeIsoDate(source.operation_date),
        expiration_date: normalizeIsoDate(source.expiration_date),
        purchase_order_reference: textOrNull(source.purchase_order_reference),
        delivery_note_references: parseReferenceList(source.delivery_note_references),
        lines: Array.isArray(source.lines) ? source.lines : []
    };
}

async function extractErrorMessage(response, fallbackMsg) {
    if (!response) return fallbackMsg;
    if (response.status === 401) {
        sessionStorage.clear();
        setTimeout(() => window.location.replace('index.html'), 1200);
        return "Sesión expirada. Redirigiendo al login...";
    }

    const err = await response.json().catch(() => ({}));
    let detail = "";

    if (err && err.detail) {
        if (typeof err.detail === 'string') {
            detail = err.detail;
        } else if (Array.isArray(err.detail)) {
            detail = err.detail
                .map(e => `${(e.loc || []).slice(-1)[0] || 'campo'}: ${e.msg}`)
                .join('\n');
        } else {
            detail = JSON.stringify(err.detail);
        }
    }

    const lowerText = detail.toLowerCase();

    if (
        response.status === 409 ||
        lowerText.includes('duplicate') ||
        lowerText.includes('duplicad') ||
        lowerText.includes('already exists') ||
        lowerText.includes('ya existe') ||
        lowerText.includes('unique constraint') ||
        lowerText.includes('hash_sha256')
    ) {
        return "Archivo o documento duplicado: ya está registrado en el sistema.";
    }
    if (response.status === 406) {
        return "Archivo bloqueado por seguridad: el antivirus ha detectado contenido malicioso.";
    }
    if (response.status === 413) {
        return "El archivo supera el tamaño máximo permitido.";
    }
    if (response.status === 415) {
        return "Formato no válido: el contenido real del archivo no corresponde al tipo permitido.";
    }

    return detail || `${fallbackMsg} (HTTP ${response.status})`;
}

async function deleteDiscardedDocument(docId) {
    if (!docId) return;
    try {
        await fetch(`/api/documents/${docId}`, {
            method: "DELETE",
            headers: getAuthHeaders(null)
        });
    } catch {
        // Silent if not applicable
    }
}

window.updateSelectedFormat = function(radioInput) {
    const radios = document.querySelectorAll('input[name="export-format"]');
    radios.forEach(r => {
        const label = r.closest('label');
        if (!label) return;
        if (r === radioInput && r.checked) {
            label.classList.add('border-emerald-500', 'bg-emerald-50/40');
            label.classList.remove('border-gray-200');
        } else {
            label.classList.remove('border-emerald-500', 'bg-emerald-50/40');
            label.classList.add('border-gray-200');
        }
    });
};

function bindAmountCalculation(prefix) {
    const baseEl = document.getElementById(`${prefix}tax-base`);
    const pctEl = document.getElementById(`${prefix}vat-pct`);
    const vatEl = document.getElementById(`${prefix}vat-total`);
    const totalEl = document.getElementById(`${prefix}total-amount`);
    if (!baseEl || !vatEl || !totalEl) return;

    const recalculateFromBaseOrPct = () => {
        const base = parseFloat(baseEl.value);
        const pct = pctEl ? parseFloat(pctEl.value) : NaN;
        if (!isNaN(base) && !isNaN(pct)) {
            const vat = Number(((base * pct) / 100).toFixed(2));
            vatEl.value = vat.toFixed(2);
            totalEl.value = (base + vat).toFixed(2);
        } else if (!isNaN(base) || !isNaN(parseFloat(vatEl.value))) {
            const vat = parseFloat(vatEl.value) || 0;
            totalEl.value = ((isNaN(base) ? 0 : base) + vat).toFixed(2);
        }
    };

    const recalculateFromVat = () => {
        const base = parseFloat(baseEl.value) || 0;
        const vat = parseFloat(vatEl.value) || 0;
        totalEl.value = (base + vat).toFixed(2);
        if (pctEl && base > 0) {
            pctEl.value = ((vat / base) * 100).toFixed(2);
        }
    };

    baseEl.addEventListener('input', recalculateFromBaseOrPct);
    if (pctEl) pctEl.addEventListener('input', recalculateFromBaseOrPct);
    vatEl.addEventListener('input', recalculateFromVat);
}

// ==========================================
// DYNAMIC INVOICE LINES MANAGEMENT
// ==========================================

window.addInvoiceLineRow = function(containerId, line = {}) {
    const container = document.getElementById(containerId);
    if (!container) return;

    const row = document.createElement("div");
    row.className = "invoice-line-row grid grid-cols-1 sm:grid-cols-12 gap-2 items-center bg-slate-50 border border-gray-200 rounded-lg p-2.5";

    const desc = escapeHtml(line.description || "");
    const qty = line.quantity ?? 1;
    const price = line.unit_price ?? 0;
    const discount = line.discount_amount ?? "";
    const total = line.total ?? (Number(qty) * Number(price) - (Number(discount) || 0)).toFixed(2);

    row.innerHTML = `
        <input type="text" data-field="description" placeholder="Descripción *" value="${desc}" maxlength="1000" required class="sm:col-span-4 bg-white border border-gray-300 rounded-md px-2.5 py-1.5 text-xs" />
        <input type="number" data-field="quantity" placeholder="Cant." step="0.01" min="0.01" value="${qty}" required class="sm:col-span-2 bg-white border border-gray-300 rounded-md px-2.5 py-1.5 text-xs" />
        <input type="number" data-field="unit_price" placeholder="Precio u." step="0.01" min="0" value="${price}" required class="sm:col-span-2 bg-white border border-gray-300 rounded-md px-2.5 py-1.5 text-xs" />
        <input type="number" data-field="discount_amount" placeholder="Dto. (€)" step="0.01" min="0" value="${discount}" class="sm:col-span-1 bg-white border border-gray-300 rounded-md px-2 py-1.5 text-xs" />
        <input type="number" data-field="total" placeholder="Total" step="0.01" min="0" value="${total}" required class="sm:col-span-2 bg-white border border-gray-300 rounded-md px-2.5 py-1.5 text-xs font-semibold" />
        <button type="button" onclick="this.closest('.invoice-line-row').remove()" class="sm:col-span-1 text-red-500 hover:text-red-700 text-xs font-bold py-1" title="Eliminar línea">✕</button>
    `;

    const qtyEl = row.querySelector('[data-field="quantity"]');
    const priceEl = row.querySelector('[data-field="unit_price"]');
    const discountEl = row.querySelector('[data-field="discount_amount"]');
    const totalEl = row.querySelector('[data-field="total"]');

    const recalculateLine = () => {
        const q = parseFloat(qtyEl.value) || 0;
        const p = parseFloat(priceEl.value) || 0;
        const d = parseFloat(discountEl.value) || 0;
        totalEl.value = Math.max(0, q * p - d).toFixed(2);
    };

    qtyEl.addEventListener("input", recalculateLine);
    priceEl.addEventListener("input", recalculateLine);
    discountEl.addEventListener("input", recalculateLine);

    container.appendChild(row);
};

function readLinesFromContainer(containerId) {
    const container = document.getElementById(containerId);
    if (!container) return [];

    const rows = Array.from(container.querySelectorAll(".invoice-line-row"));
    const lines = [];

    for (const row of rows) {
        const description = row.querySelector('[data-field="description"]')?.value?.trim() || "";
        const quantity = parseFloat(row.querySelector('[data-field="quantity"]')?.value);
        const unit_price = parseFloat(row.querySelector('[data-field="unit_price"]')?.value);
        const discountRaw = row.querySelector('[data-field="discount_amount"]')?.value?.trim();
        const total = parseFloat(row.querySelector('[data-field="total"]')?.value);

        if (!description) continue;
        lines.push({
            description,
            quantity: isNaN(quantity) || quantity <= 0 ? 1 : quantity,
            unit_price: isNaN(unit_price) || unit_price < 0 ? 0 : unit_price,
            discount_amount: discountRaw === "" || discountRaw === undefined ? null : Math.max(0, parseFloat(discountRaw) || 0),
            total: isNaN(total) || total < 0 ? 0 : total
        });
    }
    return lines;
}

function renderLines(containerId, lines = []) {
    const container = document.getElementById(containerId);
    if (!container) return;
    container.innerHTML = "";
    if (Array.isArray(lines)) {
        lines.forEach(l => window.addInvoiceLineRow(containerId, l));
    }
}

window.toggleVerificationInvoiceFields = function() {
    const type = document.getElementById("batch-conf-doc-type")?.value || "FACTURA";
    const section = document.getElementById("batch-invoice-fields");
    if (section) {
        section.classList.toggle("hidden", type !== "FACTURA");
    }
};

// ==========================================
// GLOBAL INITIALIZATION
// ==========================================

document.addEventListener('DOMContentLoaded', async () => {
    let user = null;
    if (typeof verifyAccess === 'function') {
        user = await verifyAccess();
        if (!user) return;
    } else {
        try {
            user = JSON.parse(sessionStorage.getItem('user'));
        } catch {
            user = null;
        }
    }

    dashboardUserRole = normalizeUserRole(user);
    applyDashboardRoleVisibility();

    const dropZoneSingle = document.getElementById("drop-zone-single");
    const inputSingle = document.getElementById("input-file-single");
    if (dropZoneSingle && inputSingle) {
        dropZoneSingle.addEventListener("click", () => inputSingle.click());
        dropZoneSingle.addEventListener("dragover", (e) => {
            e.preventDefault();
            dropZoneSingle.classList.add("border-emerald-500", "bg-emerald-50/60");
        });
        dropZoneSingle.addEventListener("dragleave", () => {
            dropZoneSingle.classList.remove("border-emerald-500", "bg-emerald-50/60");
        });
        dropZoneSingle.addEventListener("drop", (e) => {
            e.preventDefault();
            dropZoneSingle.classList.remove("border-emerald-500", "bg-emerald-50/60");
            if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
                startProcessing([e.dataTransfer.files[0]], "single");
            }
        });
    }

    const dropZoneUnified = document.getElementById("drop-zone-unified");
    const inputUnified = document.getElementById("input-file-unified");
    if (dropZoneUnified && inputUnified) {
        dropZoneUnified.addEventListener("click", () => inputUnified.click());
        dropZoneUnified.addEventListener("dragover", (e) => {
            e.preventDefault();
            dropZoneUnified.classList.add("border-emerald-500", "bg-emerald-50/50");
        });
        dropZoneUnified.addEventListener("dragleave", () => {
            dropZoneUnified.classList.remove("border-emerald-500", "bg-emerald-50/50");
        });
        dropZoneUnified.addEventListener("drop", (e) => {
            e.preventDefault();
            dropZoneUnified.classList.remove("border-emerald-500", "bg-emerald-50/50");
            if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
                startSmartIngestion(Array.from(e.dataTransfer.files));
            }
        });
    }

    const dropZoneBatch = document.getElementById("drop-zone");
    const fileInputBatch = document.getElementById("input-file-dashboard");
    if (dropZoneBatch && fileInputBatch) {
        dropZoneBatch.addEventListener("click", () => fileInputBatch.click());
        dropZoneBatch.addEventListener("dragover", (e) => {
            e.preventDefault();
            dropZoneBatch.classList.add("border-emerald-500", "bg-emerald-50/50");
        });
        dropZoneBatch.addEventListener("dragleave", () => {
            dropZoneBatch.classList.remove("border-emerald-500", "bg-emerald-50/50");
        });
        dropZoneBatch.addEventListener("drop", (e) => {
            e.preventDefault();
            dropZoneBatch.classList.remove("border-emerald-500", "bg-emerald-50/50");
            if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
                startProcessing(Array.from(e.dataTransfer.files), "batch");
            }
        });
    }

    document.getElementById("inv-filter-search")?.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
            e.preventDefault();
            loadInvoicesList(true);
        }
    });

    document.getElementById("note-filter-search")?.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
            e.preventDefault();
            loadDeliveryNotesList(true);
        }
    });

    document.getElementById("doc-filter-search")?.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
            e.preventDefault();
            loadDocumentsList(true);
        }
    });

    // Close management windows with Escape key
    document.addEventListener("keydown", (e) => {
        if (e.key !== "Escape") return;
        const subModals = [
            { id: "modal-dashboard-alert", close: closeDashboardNotice },
            { id: "modal-confirm-delete-doc", close: closeConfirmDeleteDocModal },
            { id: "modal-confirm-delete-record", close: closeConfirmDeleteRecordModal },
            { id: "modal-document-viewer", close: closeDocumentViewer },
            { id: "modal-invoice-crud", close: closeInvoiceCrudModal },
            { id: "modal-delivery-note-crud", close: closeDeliveryNoteCrudModal },
            { id: "modal-batch-verification", close: () => { closeBatchVerificationModal(); refreshDashboardViews({ resetDocuments: false }); } },
            { id: "modal-final-report", close: closeFinalReport },
            { id: "modal-unified-ingestion", close: closeUnifiedIngestionModal },
            { id: "modal-invoice-management", close: closeInvoicesModal },
            { id: "modal-delivery-note-management", close: closeDeliveryNotesModal },
            { id: "modal-export", close: closeExportModal },
            { id: "modal-structured-import", close: closeStructuredImportModal }
        ];
        for (const m of subModals) {
            const el = document.getElementById(m.id);
            if (el && !el.classList.contains("hidden")) {
                m.close();
                break;
            }
        }
    });

    bindAmountCalculation("batch-conf-");
    bindAmountCalculation("crud-inv-");
    bindAmountCalculation("crud-note-");
    initPreview();
    initDraggableModals();
    loadDocumentsList(true);
});

// ==========================================
// MANAGEMENT WINDOWS OPEN / CLOSE
// ==========================================

window.openInvoicesModal = function() {
    if (!canReadBusinessRecords()) {
        showDashboardNotice("Acceso restringido", "Tu rol actual no tiene permisos para consultar facturas.", "warning");
        return;
    }
    resetModalPosition("modal-invoice-management");
    document.getElementById("modal-invoice-management")?.classList.remove("hidden");
    loadInvoicesList(true);
};

window.closeInvoicesModal = function() {
    document.getElementById("modal-invoice-management")?.classList.add("hidden");
};

window.openDeliveryNotesModal = function() {
    if (!canReadBusinessRecords()) {
        showDashboardNotice("Acceso restringido", "Tu rol actual no tiene permisos para consultar albaranes.", "warning");
        return;
    }
    resetModalPosition("modal-delivery-note-management");
    document.getElementById("modal-delivery-note-management")?.classList.remove("hidden");
    loadDeliveryNotesList(true);
};

window.closeDeliveryNotesModal = function() {
    document.getElementById("modal-delivery-note-management")?.classList.add("hidden");
};

window.openExportModal = function() {
    if (!canWriteDocuments()) {
        showDashboardNotice("Acceso restringido", "Tu rol actual no tiene permisos para exportar documentos.", "warning");
        return;
    }
    resetModalPosition("modal-export");
    document.getElementById("modal-export")?.classList.remove("hidden");
    loadExportPreview();
};

window.closeExportModal = function() {
    document.getElementById("modal-export")?.classList.add("hidden");
};

window.openSingleIngestionModal = function() {
    resetModalPosition("modal-single-ingestion");
    document.getElementById("modal-single-ingestion")?.classList.remove("hidden");
};

window.closeSingleIngestionModal = function() {
    document.getElementById("modal-single-ingestion")?.classList.add("hidden");
};

window.openBatchIngestionModal = function() {
    resetModalPosition("modal-batch-ingestion");
    document.getElementById("modal-batch-ingestion")?.classList.remove("hidden");
};

window.closeBatchIngestionModal = function() {
    document.getElementById("modal-batch-ingestion")?.classList.add("hidden");
};

window.openMyDocumentsModal = function() {
    document.getElementById("section-my-documents")?.scrollIntoView({ behavior: "smooth" });
    loadDocumentsList(true);
};


// ==========================================
// UNIFIED FLOW: SINGLE AND BATCH INGESTION
// ==========================================

const batchState = {
    mode: "batch",
    files: [],
    currentIndex: 0,
    succeeded: 0,
    saved: [],
    errors: []
};

window.handleSingleFileSelected = function(event) {
    if (event.target.files && event.target.files.length > 0) {
        startProcessing([event.target.files[0]], "single");
    }
};

window.handleSingleCameraSelected = function(event) {
    if (event.target.files && event.target.files.length > 0) {
        startProcessing([event.target.files[0]], "single");
        event.target.value = "";
    }
};

window.handleFileSelected = function(event) {
    if (event.target.files && event.target.files.length > 0) {
        startProcessing(Array.from(event.target.files), "batch");
    }
};

function startProcessing(files, mode = "batch") {
    const validFiles = [];
    const initialErrors = [];

    for (const file of files) {
        const validationError = validateUploadFile(file);
        if (validationError) {
            initialErrors.push({ file: file.name, reason: validationError });
        } else {
            validFiles.push(file);
        }
    }

    batchState.mode = mode;
    batchState.files = validFiles;
    batchState.currentIndex = 0;
    batchState.succeeded = 0;
    batchState.saved = [];
    batchState.errors = initialErrors;

    processNextBatchFile();
}

function getProgressElements() {
    return {
        progressCard: document.getElementById("import-progress-card"),
        statusText: document.getElementById("import-status-text"),
        statusSubtext: document.getElementById("import-status-subtext")
    };
}

async function processNextBatchFile() {
    const { progressCard, statusText, statusSubtext } = getProgressElements();

    if (batchState.currentIndex >= batchState.files.length) {
        if (progressCard) progressCard.classList.add("hidden");

        const unifiedInput = document.getElementById("input-file-unified");
        if (unifiedInput) unifiedInput.value = "";

        refreshDashboardViews({
            resetDocuments: true,
            resetInvoices: true,
            resetDeliveryNotes: true,
            exportPreview: true
        });
        closeUnifiedIngestionModal();

        const totalProcessed = batchState.saved.length + batchState.errors.length;
        const isSingle = (batchState.mode === "single" || batchState.mode === "existing") && totalProcessed === 1;
        const reportTitle = isSingle
            ? (batchState.errors.length > 0 ? "Documento Descartado o con Incidencias" : "Documento Guardado Correctamente")
            : (batchState.errors.length > 0 ? "Lote Finalizado con Incidencias" : "Lote Procesado Correctamente");

        showFinalReport({
            title: reportTitle,
            total: totalProcessed,
            saved: batchState.saved,
            errors: batchState.errors
        });
        return;
    }

    const file = batchState.files[batchState.currentIndex];
    const total = batchState.files.length;
    const currentNum = batchState.currentIndex + 1;
    const prefix = total > 1 ? `[${currentNum}/${total}] ` : "";

    if (progressCard) progressCard.classList.remove("hidden");

    try {
        if (statusText) statusText.innerText = `${prefix}Subiendo ${file.name}...`;
        if (statusSubtext) statusSubtext.innerText = "Aislamiento Zero-Trust y escaneo con ClamAV...";

        const formData = new FormData();
        formData.append("file", file);

        const uploadRes = await fetch("/api/documents/upload", {
            method: "POST",
            headers: getAuthHeaders(null),
            body: formData
        });

        if (!uploadRes.ok) {
            throw new Error(await extractErrorMessage(uploadRes, "Error en la subida."));
        }

        const uploadData = await uploadRes.json();
        const docId = uploadData.file_id || uploadData.id;
        if (!docId) throw new Error("El servidor no devolvió un identificador de archivo válido.");

        // USER role can upload originals but cannot run extraction or confirmation
        if (!canWriteDocuments()) {
            batchState.succeeded++;
            batchState.saved.push({
                file: file.name,
                detail: "Original subido y almacenado correctamente."
            });
            batchState.currentIndex++;
            processNextBatchFile();
            return;
        }

        if (statusText) statusText.innerText = `${prefix}Extrayendo datos de ${file.name}...`;
        if (statusSubtext) statusSubtext.innerText = "El modelo multimodal está analizando los campos...";

        const extractRes = await fetch(`/api/documents/${docId}/extract`, {
            method: "POST",
            headers: getAuthHeaders()
        });

        if (!extractRes.ok) {
            throw new Error(await extractErrorMessage(extractRes, "Error durante la extracción IA."));
        }

        const extraction = await extractRes.json();
        const data = extraction.data || extraction;

        if (progressCard) progressCard.classList.add("hidden");
        openBatchVerificationModal(docId, file.name, currentNum, total, data);

    } catch (error) {
        console.error(`Error processing ${file.name}:`, error);
        batchState.errors.push({ file: file.name, reason: error.message });
        batchState.currentIndex++;
        processNextBatchFile();
    }
}

function openBatchVerificationModal(docId, fileName, currentNum, total, data) {
    hideConfirmationModalError();
    resetModalPosition("modal-batch-verification");

    const setVal = (id, val) => {
        const el = document.getElementById(id);
        if (el) el.value = val !== undefined && val !== null ? val : "";
    };

    const docType = (data.tipo_documento || data.document_type || "FACTURA").toUpperCase();
    const selectMap = {
        "INVOICE": "FACTURA",
        "FACTURA": "FACTURA",
        "DELIVERY_NOTE": "ALBARAN",
        "ALBARAN": "ALBARAN",
        "ALBARÁN": "ALBARAN"
    };

    const isSingle = total === 1;
    document.getElementById("batch-modal-progress").innerText = isSingle ? "Documento Individual" : `Archivo ${currentNum} de ${total}`;
    document.getElementById("batch-modal-filename").innerText = fileName;

    const btnCancelBatch = document.getElementById("btn-cancel-batch");
    if (btnCancelBatch) btnCancelBatch.classList.toggle("hidden", isSingle);

    const btnSkip = document.getElementById("btn-skip-batch");
    if (btnSkip) {
        btnSkip.innerText = batchState.mode === "existing"
            ? "Cancelar"
            : (isSingle ? "Descartar Archivo" : "Omitir archivo");
    }

    const btnSubmit = document.getElementById("btn-submit-batch-item");
    if (btnSubmit) {
        btnSubmit.innerText = isSingle
            ? "Verificado: Cifrar y Guardar"
            : (currentNum < total ? "Cifrar, Guardar y Siguiente →" : "Cifrar, Guardar y Finalizar Lote");
    }

    const base = Number(data.base_imponible ?? data.document_base_amount ?? 0);
    const vat = Number(data.iva_total ?? data.vat_amount ?? data.total_impuestos ?? 0);
    const pct = data.vat_percentage ?? (base > 0 ? Number(((vat / base) * 100).toFixed(2)) : 21.0);

    setVal("batch-conf-doc-id", docId);
    setVal("batch-conf-doc-type", selectMap[docType] || "FACTURA");
    setVal("batch-conf-doc-number", data.numero_documento || data.document_id || "");
    setVal("batch-conf-issuer-tax-id", data.emisor_cif || data.emitter_cif || "");
    setVal("batch-conf-issuer-name", data.emisor_nombre || data.emitter_name || "");
    setVal("batch-conf-receiver-tax-id", data.receptor_cif || data.receiver_cif || "");
    setVal("batch-conf-receiver-name", data.receptor_nombre || data.receiver_name || "");
    setVal("batch-conf-issue-date", normalizeIsoDate(data.fecha_emision || data.document_date) || new Date().toISOString().split("T")[0]);
    setVal("batch-conf-tax-base", base);
    setVal("batch-conf-vat-pct", pct);
    setVal("batch-conf-vat-total", vat);
    setVal("batch-conf-total-amount", data.importe_total ?? data.total ?? 0.0);

    setVal("batch-conf-description", data.description || data.descripcion || "");
    setVal("batch-conf-operation-date", normalizeIsoDate(data.operation_date || data.fecha_operacion) || "");
    setVal("batch-conf-due-date", normalizeIsoDate(data.expiration_date || data.fecha_vencimiento) || "");
    setVal("batch-conf-po-ref", data.purchase_order_reference || data.referencia_pedido || "");
    const refs = data.delivery_note_references || data.albaranes || [];
    setVal("batch-conf-delivery-notes", Array.isArray(refs) ? refs.join(", ") : refs);
    renderLines("batch-lines-container", data.lines || data.lineas || []);

    toggleVerificationInvoiceFields();
    document.getElementById("modal-batch-verification")?.classList.remove("hidden");
}

function closeBatchVerificationModal() {
    document.getElementById("modal-batch-verification")?.classList.add("hidden");
    document.getElementById("form-batch-verification")?.reset();
    renderLines("batch-lines-container", []);
    hideConfirmationModalError();
}

function showConfirmationModalError(message) {
    const box = document.getElementById("batch-modal-error");
    const text = document.getElementById("batch-modal-error-text");
    if (!box || !text) return;
    text.innerText = message;
    box.classList.remove("hidden");
    box.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

window.hideConfirmationModalError = function() {
    const box = document.getElementById("batch-modal-error");
    const text = document.getElementById("batch-modal-error-text");
    if (box) box.classList.add("hidden");
    if (text) text.innerText = "";
};

window.saveAndContinueBatch = async function(event) {
    event.preventDefault();

    const docId = document.getElementById("batch-conf-doc-id")?.value;
    const file = batchState.files[batchState.currentIndex];
    const btn = document.getElementById("btn-submit-batch-item");
    const originalBtnText = btn ? btn.innerText : "";

    const payload = buildSavePayload({
        tipo_documento: document.getElementById("batch-conf-doc-type")?.value,
        numero_documento: document.getElementById("batch-conf-doc-number")?.value,
        emisor_cif: document.getElementById("batch-conf-issuer-tax-id")?.value,
        emisor_nombre: document.getElementById("batch-conf-issuer-name")?.value,
        receptor_cif: document.getElementById("batch-conf-receiver-tax-id")?.value,
        receptor_nombre: document.getElementById("batch-conf-receiver-name")?.value,
        fecha_emision: document.getElementById("batch-conf-issue-date")?.value,
        base_imponible: document.getElementById("batch-conf-tax-base")?.value,
        iva_pct: document.getElementById("batch-conf-vat-pct")?.value,
        iva_total: document.getElementById("batch-conf-vat-total")?.value,
        importe_total: document.getElementById("batch-conf-total-amount")?.value,
        description: document.getElementById("batch-conf-description")?.value,
        operation_date: document.getElementById("batch-conf-operation-date")?.value,
        expiration_date: document.getElementById("batch-conf-due-date")?.value,
        purchase_order_reference: document.getElementById("batch-conf-po-ref")?.value,
        delivery_note_references: document.getElementById("batch-conf-delivery-notes")?.value,
        lines: readLinesFromContainer("batch-lines-container")
    });

    hideConfirmationModalError();

    try {
        if (btn) {
            btn.innerText = "Verificando y guardando...";
            btn.disabled = true;
        }

        const alreadyExists = await documentDuplicateExists(payload.document_id);
        if (alreadyExists) {
            throw new Error(`Documento duplicado: el número "${payload.document_id}" ya está registrado en el sistema.`);
        }

        const res = await fetch(`/api/documents/${docId}/save`, {
            method: "POST",
            headers: getAuthHeaders("application/json"),
            body: JSON.stringify(payload)
        });

        if (!res.ok) {
            throw new Error(await extractErrorMessage(res, "Error al persistir y cifrar el documento."));
        }

        batchState.succeeded++;
        batchState.saved.push({
            file: file?.name || payload.document_id,
            detail: `${payload.document_type === 'DELIVERY_NOTE' ? 'ALBARÁN' : 'FACTURA'} · Nº ${payload.document_id} · ${payload.emitter_name} · ${Number(payload.total).toFixed(2)} €`
        });

        closeBatchVerificationModal();
        batchState.currentIndex++;
        processNextBatchFile();

    } catch (error) {
        showConfirmationModalError(error.message);
        if (btn) btn.innerText = originalBtnText;
    } finally {
        if (btn) btn.disabled = false;
    }
};

window.skipCurrentBatchFile = async function() {
    if (batchState.mode === "existing") {
        closeBatchVerificationModal();
        loadDocumentsList(false);
        return;
    }

    const docId = document.getElementById("batch-conf-doc-id")?.value;
    const file = batchState.files[batchState.currentIndex];
    if (file) {
        batchState.errors.push({
            file: file.name,
            reason: "Descartado y eliminado manualmente durante la revisión humana."
        });
    }
    closeBatchVerificationModal();
    await deleteDiscardedDocument(docId);
    batchState.currentIndex++;
    processNextBatchFile();
};

window.processPendingDocument = async function(docId, filename, btnEl = null) {
    if (!canWriteDocuments()) {
        showDashboardNotice("Acceso restringido", "Tu rol actual no tiene permisos para procesar o extraer documentos.", "warning");
        return;
    }
    if (!docId) return;

    const originalText = btnEl ? btnEl.textContent : "Procesar";
    if (btnEl) {
        btnEl.disabled = true;
        btnEl.textContent = "Procesando...";
    }

    try {
        const extractRes = await fetch(`/api/documents/${encodeURIComponent(docId)}/extract`, {
            method: "POST",
            headers: getAuthHeaders()
        });

        if (!extractRes.ok) {
            throw new Error(await extractErrorMessage(extractRes, "Error durante la extracción IA del documento."));
        }

        const extraction = await extractRes.json();
        const data = extraction.data || extraction;

        refreshDashboardViews({ resetDocuments: false });

        batchState.mode = "existing";
        batchState.files = [{ name: filename }];
        batchState.currentIndex = 0;
        batchState.succeeded = 0;
        batchState.saved = [];
        batchState.errors = [];

        openBatchVerificationModal(docId, filename, 1, 1, data);
    } catch (error) {
        console.error(`Error extracting existing document ${docId}:`, error);
        refreshDashboardViews({ resetDocuments: false });
        showDashboardNotice("Error al procesar documento", error.message, "error");
    } finally {
        if (btnEl) {
            btnEl.disabled = false;
            btnEl.textContent = originalText;
        }
    }
};

window.cancelEntireBatch = async function() {
    const docId = document.getElementById("batch-conf-doc-id")?.value;
    const remaining = batchState.files.slice(batchState.currentIndex);
    remaining.forEach(f => {
        batchState.errors.push({
            file: f.name,
            reason: "Lote cancelado por el usuario."
        });
    });
    closeBatchVerificationModal();
    await deleteDiscardedDocument(docId);
    batchState.currentIndex = batchState.files.length;
    processNextBatchFile();
};

// ==========================================
// INVOICE MANAGEMENT (CRUD /api/invoices)
// ==========================================

const invoicesState = {
    skip: 0,
    limit: 10,
    total: 0
};

window.clearInvoiceFilters = function() {
    ["inv-filter-search", "inv-filter-start", "inv-filter-end"].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.value = "";
    });
    const sortEl = document.getElementById("inv-filter-sort");
    if (sortEl) sortEl.value = "invoice_date:desc";
    loadInvoicesList(true);
};

window.changeInvoicesPage = function(delta) {
    const nextSkip = invoicesState.skip + delta * invoicesState.limit;
    if (nextSkip < 0 || nextSkip >= invoicesState.total) return;
    invoicesState.skip = nextSkip;
    loadInvoicesList(false);
};

window.loadInvoicesList = async function(resetPage = false) {
    if (resetPage) invoicesState.skip = 0;

    const tbody = document.getElementById("invoices-list-body");
    if (!tbody) return;

    tbody.innerHTML = `<tr><td colspan="8" class="px-6 py-6 text-center text-sm text-gray-500">Cargando facturas...</td></tr>`;

    const search = document.getElementById("inv-filter-search")?.value?.trim() || "";
    const startDate = document.getElementById("inv-filter-start")?.value || "";
    const endDate = document.getElementById("inv-filter-end")?.value || "";
    const [sortBy, sortOrder] = (document.getElementById("inv-filter-sort")?.value || "invoice_date:desc").split(":");

    const params = new URLSearchParams({
        skip: String(invoicesState.skip),
        limit: String(invoicesState.limit),
        sort_by: sortBy || "invoice_date",
        sort_order: sortOrder || "desc"
    });
    if (search) params.append("search_term", search);
    if (startDate) params.append("start_date", startDate);
    if (endDate) params.append("end_date", endDate);

    try {
        const res = await fetch(`/api/invoices?${params.toString()}`, {
            headers: getAuthHeaders()
        });

        if (!res.ok) {
            const msg = await extractErrorMessage(res, "No se pudieron cargar las facturas.");
            tbody.innerHTML = `<tr><td colspan="8" class="px-6 py-6 text-center text-sm text-red-500">${escapeHtml(msg)}</td></tr>`;
            return;
        }

        const data = await res.json();
        const items = data.items || [];
        invoicesState.total = Number(data.total || 0);

        const totalLabel = document.getElementById("inv-total-label");
        if (totalLabel) totalLabel.innerText = `Mostrando ${items.length} de ${invoicesState.total} facturas`;

        const currentPage = Math.floor(invoicesState.skip / invoicesState.limit) + 1;
        const totalPages = Math.max(1, Math.ceil(invoicesState.total / invoicesState.limit));
        const pageInfo = document.getElementById("inv-page-info");
        if (pageInfo) pageInfo.innerText = `Página ${currentPage} de ${totalPages}`;

        const btnPrev = document.getElementById("inv-btn-prev");
        const btnNext = document.getElementById("inv-btn-next");
        if (btnPrev) btnPrev.disabled = invoicesState.skip <= 0;
        if (btnNext) btnNext.disabled = invoicesState.skip + invoicesState.limit >= invoicesState.total;

        if (items.length === 0) {
            tbody.innerHTML = `<tr><td colspan="8" class="px-6 py-8 text-center text-sm text-gray-500">No hay facturas que coincidan con los filtros.</td></tr>`;
            return;
        }

        const isWriter = canWriteDocuments();

        tbody.innerHTML = "";
        items.forEach(inv => {
            registerKnownCompany(inv.emitter_id);
            registerKnownCompany(inv.receiver_id);

            const base = Number(inv.invoice_base_amount || 0).toFixed(2);
            const vat = Number(inv.vat_amount || 0).toFixed(2);
            const total = Number(inv.total || 0).toFixed(2);
            const numLines = Array.isArray(inv.lines) ? inv.lines.length : 0;

            const actionsHTML = isWriter
                ? `<button type="button" onclick="openEditInvoiceModal('${escapeHtml(inv.invoice_id)}')" class="text-indigo-600 hover:text-indigo-900">Editar</button>
                   <button type="button" onclick="deleteInvoice('${escapeHtml(inv.invoice_id)}', '${escapeHtml(inv.invoice_number)}')" class="text-red-600 hover:text-red-800">Eliminar</button>`
                : `<span class="text-gray-400 font-normal">Solo lectura</span>`;

            const tr = document.createElement("tr");
            tr.className = "hover:bg-slate-50 transition-colors";
            tr.innerHTML = `
                <td class="px-5 py-3.5 whitespace-nowrap">
                    <div class="text-sm font-semibold text-gray-900">${escapeHtml(inv.invoice_number)}</div>
                    ${inv.description ? `<div class="text-xs text-gray-500 truncate max-w-xs">${escapeHtml(inv.description)}</div>` : ""}
                </td>
                <td class="px-5 py-3.5 whitespace-nowrap text-sm text-gray-600">${escapeHtml(inv.invoice_date || "—")}</td>
                <td class="px-5 py-3.5 whitespace-nowrap text-sm text-gray-600">${escapeHtml(inv.expiration_date || "—")}</td>
                <td class="px-5 py-3.5 whitespace-nowrap text-sm text-right text-gray-700">${base} €</td>
                <td class="px-5 py-3.5 whitespace-nowrap text-sm text-right text-gray-700">${vat} €</td>
                <td class="px-5 py-3.5 whitespace-nowrap text-sm text-right font-bold text-gray-900">${total} €</td>
                <td class="px-5 py-3.5 whitespace-nowrap text-center">
                    <span class="px-2 py-0.5 text-xs font-semibold rounded-full bg-indigo-50 text-indigo-700">${numLines}</span>
                </td>
                <td class="px-5 py-3.5 whitespace-nowrap text-right text-xs font-semibold space-x-2">
                    ${actionsHTML}
                </td>
            `;
            tbody.appendChild(tr);
        });

        updateCompaniesDatalist();
    } catch (error) {
        console.error("Error loading invoices:", error);
        tbody.innerHTML = `<tr><td colspan="8" class="px-6 py-6 text-center text-sm text-red-500">Error de conexión al cargar facturas.</td></tr>`;
    }
};

function showInvoiceModalError(message) {
    const box = document.getElementById("crud-inv-error");
    const text = document.getElementById("crud-inv-error-text");
    if (!box || !text) return;
    text.innerText = message;
    box.classList.remove("hidden");
}

window.hideInvoiceModalError = function() {
    const box = document.getElementById("crud-inv-error");
    const text = document.getElementById("crud-inv-error-text");
    if (box) box.classList.add("hidden");
    if (text) text.innerText = "";
};

window.openNewInvoiceModal = function() {

    if (!canWriteDocuments()) {
        showDashboardNotice("Acceso de solo lectura", "Tu rol actual no tiene permisos para subir o modificar documentos.", "warning");
        return;
    }
    hideInvoiceModalError();
    resetModalPosition("modal-invoice-crud");
    document.getElementById("form-invoice-crud")?.reset();
    document.getElementById("crud-inv-id").value = "";
    document.getElementById("crud-inv-title").innerText = "Nueva Factura";
    document.getElementById("crud-inv-subtitle").innerText = "Crear factura manual sin archivo asociado (POST /api/invoices)";
    document.getElementById("crud-inv-date").value = new Date().toISOString().split("T")[0];
    document.getElementById("crud-inv-vat-pct").value = "21.00";
    renderLines("crud-inv-lines-container", []);
    document.getElementById("modal-invoice-crud")?.classList.remove("hidden");
};

window.openEditInvoiceModal = async function(invoiceId) {
    hideInvoiceModalError();
    resetModalPosition("modal-invoice-crud");

    try {
        const res = await fetch(`/api/invoices/${invoiceId}`, {
            headers: getAuthHeaders()
        });
        if (!res.ok) {
            throw new Error(await extractErrorMessage(res, "No se pudo obtener el detalle de la factura."));
        }

        const inv = await res.json();
        const setVal = (id, val) => {
            const el = document.getElementById(id);
            if (el) el.value = val !== undefined && val !== null ? val : "";
        };

        document.getElementById("crud-inv-title").innerText = `Editar Factura ${inv.invoice_number}`;
        document.getElementById("crud-inv-subtitle").innerText = `ID: ${inv.invoice_id} (PUT /api/invoices/{invoice_id})`;

        setVal("crud-inv-id", inv.invoice_id);
        setVal("crud-inv-number", inv.invoice_number);
        setVal("crud-inv-date", inv.invoice_date);
        setVal("crud-inv-po-ref", inv.purchase_order_reference);
        setVal("crud-inv-emitter-id", inv.emitter_id);
        setVal("crud-inv-receiver-id", inv.receiver_id);
        setVal("crud-inv-op-date", inv.operation_date);
        setVal("crud-inv-exp-date", inv.expiration_date);
        setVal("crud-inv-delivery-notes", Array.isArray(inv.delivery_note_references) ? inv.delivery_note_references.join(", ") : "");
        setVal("crud-inv-description", inv.description);
        setVal("crud-inv-tax-base", inv.invoice_base_amount);
        setVal("crud-inv-vat-pct", inv.vat_percentage);
        setVal("crud-inv-vat-total", inv.vat_amount);
        setVal("crud-inv-total-amount", inv.total);
        renderLines("crud-inv-lines-container", inv.lines || []);

        document.getElementById("modal-invoice-crud")?.classList.remove("hidden");
    } catch (error) {
        showDashboardNotice("Error al abrir factura", error.message, "error");
    }
};

window.closeInvoiceCrudModal = function() {
    document.getElementById("modal-invoice-crud")?.classList.add("hidden");
    document.getElementById("form-invoice-crud")?.reset();
    renderLines("crud-inv-lines-container", []);
    hideInvoiceModalError();
};

window.saveInvoiceCrud = async function(event) {
    event.preventDefault();
    hideInvoiceModalError();

    const invoiceId = document.getElementById("crud-inv-id")?.value?.trim();
    const isEdit = Boolean(invoiceId);
    const btn = document.getElementById("btn-save-invoice-crud");

    const payload = {
        emitter_id: document.getElementById("crud-inv-emitter-id")?.value?.trim(),
        receiver_id: document.getElementById("crud-inv-receiver-id")?.value?.trim(),
        invoice_number: document.getElementById("crud-inv-number")?.value?.trim(),
        description: textOrNull(document.getElementById("crud-inv-description")?.value),
        invoice_date: document.getElementById("crud-inv-date")?.value,
        operation_date: normalizeIsoDate(document.getElementById("crud-inv-op-date")?.value),
        expiration_date: normalizeIsoDate(document.getElementById("crud-inv-exp-date")?.value),
        invoice_base_amount: parseFloat(document.getElementById("crud-inv-tax-base")?.value) || 0,
        vat_percentage: parseFloat(document.getElementById("crud-inv-vat-pct")?.value) || 0,
        vat_amount: parseFloat(document.getElementById("crud-inv-vat-total")?.value) || 0,
        total: parseFloat(document.getElementById("crud-inv-total-amount")?.value) || 0,
        lines: readLinesFromContainer("crud-inv-lines-container"),
        purchase_order_reference: textOrNull(document.getElementById("crud-inv-po-ref")?.value),
        delivery_note_references: parseReferenceList(document.getElementById("crud-inv-delivery-notes")?.value)
    };

    try {
        if (btn) {
            btn.innerText = "Guardando...";
            btn.disabled = true;
        }

        const url = isEdit ? `/api/invoices/${invoiceId}` : "/api/invoices";
        const method = isEdit ? "PUT" : "POST";
        if (!UUID_REGEX.test(payload.emitter_id) || !UUID_REGEX.test(payload.receiver_id)) {
            return showInvoiceModalError("Los identificadores de empresa emisora y receptora deben ser UUID válidos.");
        }
        if (!payload.invoice_number) {
            return showInvoiceModalError("El número de factura es obligatorio.");
        }
        const amountErr = validateAmounts(payload.invoice_base_amount, payload.vat_percentage, payload.vat_amount, payload.total);
        if (amountErr) return showInvoiceModalError(amountErr);
        const dateErr = validateDateRange(payload.invoice_date, payload.expiration_date, "Emisión / Vencimiento");
        if (dateErr) return showInvoiceModalError(dateErr);

        const res = await fetch(url, {
            method,
            headers: getAuthHeaders("application/json"),
            body: JSON.stringify(payload)
        });

        if (!res.ok) {
            throw new Error(await extractErrorMessage(res, "No se pudo guardar la factura."));
        }

        closeInvoiceCrudModal();
        refreshDashboardViews({
            resetDocuments: false,
            invoices: true,
            resetInvoices: !isEdit,
            exportPreview: true
        });
    } catch (error) {
        showInvoiceModalError(error.message);
    } finally {
        if (btn) {
            btn.innerText = "Guardar Factura";
            btn.disabled = false;
        }
    }
};


// ==========================================
// DELIVERY NOTES MANAGEMENT (CRUD /api/notes)
// ==========================================

const deliveryNotesState = {
    skip: 0,
    limit: 10,
    total: 0
};

window.clearDeliveryNoteFilters = function() {
    ["note-filter-search", "note-filter-start", "note-filter-end"].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.value = "";
    });
    const sortEl = document.getElementById("note-filter-sort");
    if (sortEl) sortEl.value = "delivery_date:desc";
    loadDeliveryNotesList(true);
};

window.changeDeliveryNotesPage = function(delta) {
    const nextSkip = deliveryNotesState.skip + delta * deliveryNotesState.limit;
    if (nextSkip < 0 || nextSkip >= deliveryNotesState.total) return;
    deliveryNotesState.skip = nextSkip;
    loadDeliveryNotesList(false);
};

window.loadDeliveryNotesList = async function(resetPage = false) {
    if (resetPage) deliveryNotesState.skip = 0;

    const tbody = document.getElementById("delivery-notes-list-body");
    if (!tbody) return;

    tbody.innerHTML = `<tr><td colspan="7" class="px-6 py-6 text-center text-sm text-gray-500">Cargando albaranes...</td></tr>`;

    const search = document.getElementById("note-filter-search")?.value?.trim() || "";
    const startDate = document.getElementById("note-filter-start")?.value || "";
    const endDate = document.getElementById("note-filter-end")?.value || "";
    const [sortBy, sortOrder] = (document.getElementById("note-filter-sort")?.value || "delivery_date:desc").split(":");

    const params = new URLSearchParams({
        skip: String(deliveryNotesState.skip),
        limit: String(deliveryNotesState.limit),
        sort_by: sortBy || "delivery_date",
        sort_order: sortOrder || "desc"
    });
    if (search) params.append("search_term", search);
    if (startDate) params.append("start_date", startDate);
    if (endDate) params.append("end_date", endDate);

    try {
        const res = await fetch(`/api/notes?${params.toString()}`, {
            headers: getAuthHeaders()
        });

        if (!res.ok) {
            const msg = await extractErrorMessage(res, "No se pudieron cargar los albaranes.");
            tbody.innerHTML = `<tr><td colspan="7" class="px-6 py-6 text-center text-sm text-red-500">${escapeHtml(msg)}</td></tr>`;
            return;
        }

        const data = await res.json();
        const items = data.items || [];
        deliveryNotesState.total = Number(data.total || 0);

        const totalLabel = document.getElementById("note-total-label");
        if (totalLabel) totalLabel.innerText = `Mostrando ${items.length} de ${deliveryNotesState.total} albaranes`;

        const currentPage = Math.floor(deliveryNotesState.skip / deliveryNotesState.limit) + 1;
        const totalPages = Math.max(1, Math.ceil(deliveryNotesState.total / deliveryNotesState.limit));
        const pageInfo = document.getElementById("note-page-info");
        if (pageInfo) pageInfo.innerText = `Página ${currentPage} de ${totalPages}`;

        const btnPrev = document.getElementById("note-btn-prev");
        const btnNext = document.getElementById("note-btn-next");
        if (btnPrev) btnPrev.disabled = deliveryNotesState.skip <= 0;
        if (btnNext) btnNext.disabled = deliveryNotesState.skip + deliveryNotesState.limit >= deliveryNotesState.total;

        if (items.length === 0) {
            tbody.innerHTML = `<tr><td colspan="7" class="px-6 py-8 text-center text-sm text-gray-500">No hay albaranes que coincidan con los filtros.</td></tr>`;
            return;
        }

        const isWriter = canWriteDocuments();

        tbody.innerHTML = "";
        items.forEach(note => {
            registerKnownCompany(note.supplier_id);
            registerKnownCompany(note.receiver_id);

            const base = Number(note.delivery_base_amount || 0).toFixed(2);
            const pct = Number(note.vat_percentage || 0).toFixed(2);
            const vat = Number(note.vat_amount || 0).toFixed(2);
            const total = Number(note.total || 0).toFixed(2);

            const actionsHTML = isWriter
                ? `<button type="button" onclick="openEditDeliveryNoteModal('${escapeHtml(note.delivery_id)}')" class="text-indigo-600 hover:text-indigo-900">Editar</button>
                   <button type="button" onclick="deleteDeliveryNote('${escapeHtml(note.delivery_id)}', '${escapeHtml(note.delivery_reference_number)}')" class="text-red-600 hover:text-red-800">Eliminar</button>`
                : `<span class="text-gray-400 font-normal">Solo lectura</span>`;

            const tr = document.createElement("tr");
            tr.className = "hover:bg-slate-50 transition-colors";
            tr.innerHTML = `
                <td class="px-5 py-3.5 whitespace-nowrap text-sm font-semibold text-gray-900">${escapeHtml(note.delivery_reference_number)}</td>
                <td class="px-5 py-3.5 whitespace-nowrap text-sm text-gray-600">${escapeHtml(note.delivery_date || "—")}</td>
                <td class="px-5 py-3.5 whitespace-nowrap text-sm text-right text-gray-700">${base} €</td>
                <td class="px-5 py-3.5 whitespace-nowrap text-sm text-right text-gray-600">${pct} %</td>
                <td class="px-5 py-3.5 whitespace-nowrap text-sm text-right text-gray-700">${vat} €</td>
                <td class="px-5 py-3.5 whitespace-nowrap text-sm text-right font-bold text-gray-900">${total} €</td>
                <td class="px-5 py-3.5 whitespace-nowrap text-right text-xs font-semibold space-x-2">
                    ${actionsHTML}
                </td>
            `;
            tbody.appendChild(tr);
        });

        updateCompaniesDatalist();
    } catch (error) {
        console.error("Error loading delivery notes:", error);
        tbody.innerHTML = `<tr><td colspan="7" class="px-6 py-6 text-center text-sm text-red-500">Error de conexión al cargar albaranes.</td></tr>`;
    }
};

function showDeliveryNoteModalError(message) {
    const box = document.getElementById("crud-note-error");
    const text = document.getElementById("crud-note-error-text");
    if (!box || !text) return;
    text.innerText = message;
    box.classList.remove("hidden");
}

window.hideDeliveryNoteModalError = function() {
    const box = document.getElementById("crud-note-error");
    const text = document.getElementById("crud-note-error-text");
    if (box) box.classList.add("hidden");
    if (text) text.innerText = "";
};

window.openNewDeliveryNoteModal = function() {
    if (!canWriteDocuments()) {
        showDashboardNotice("Acceso de solo lectura", "Tu rol actual no tiene permisos para subir o modificar documentos.", "warning");
        return;
    }
    hideDeliveryNoteModalError();
    resetModalPosition("modal-delivery-note-crud");
    document.getElementById("form-delivery-note-crud")?.reset();
    document.getElementById("crud-note-id").value = "";
    document.getElementById("crud-note-title").innerText = "Nuevo Albarán";
    document.getElementById("crud-note-subtitle").innerText = "Crear albarán manual sin archivo asociado (POST /api/notes)";
    document.getElementById("crud-note-date").value = new Date().toISOString().split("T")[0];
    document.getElementById("crud-note-vat-pct").value = "21.00";
    document.getElementById("modal-delivery-note-crud")?.classList.remove("hidden");
};

window.openEditDeliveryNoteModal = async function(deliveryId) {
    hideDeliveryNoteModalError();
    resetModalPosition("modal-delivery-note-crud");

    try {
        const res = await fetch(`/api/notes/${deliveryId}`, {
            headers: getAuthHeaders()
        });
        if (!res.ok) {
            throw new Error(await extractErrorMessage(res, "No se pudo obtener el detalle del albarán."));
        }

        const note = await res.json();
        const setVal = (id, val) => {
            const el = document.getElementById(id);
            if (el) el.value = val !== undefined && val !== null ? val : "";
        };

        document.getElementById("crud-note-title").innerText = `Editar Albarán ${note.delivery_reference_number}`;
        document.getElementById("crud-note-subtitle").innerText = `ID: ${note.delivery_id} (PUT /api/notes/{delivery_id})`;

        setVal("crud-note-id", note.delivery_id);
        setVal("crud-note-ref", note.delivery_reference_number);
        setVal("crud-note-date", note.delivery_date);
        setVal("crud-note-supplier-id", note.supplier_id);
        setVal("crud-note-receiver-id", note.receiver_id);
        setVal("crud-note-tax-base", note.delivery_base_amount);
        setVal("crud-note-vat-pct", note.vat_percentage);
        setVal("crud-note-vat-total", note.vat_amount);
        setVal("crud-note-total-amount", note.total);

        document.getElementById("modal-delivery-note-crud")?.classList.remove("hidden");
    } catch (error) {
        showDashboardNotice("Error al abrir albarán", error.message, "error");
    }
};

window.closeDeliveryNoteCrudModal = function() {
    document.getElementById("modal-delivery-note-crud")?.classList.add("hidden");
    document.getElementById("form-delivery-note-crud")?.reset();
    hideDeliveryNoteModalError();
};

window.saveDeliveryNoteCrud = async function(event) {
    event.preventDefault();
    hideDeliveryNoteModalError();

    const deliveryId = document.getElementById("crud-note-id")?.value?.trim();
    const isEdit = Boolean(deliveryId);
    const btn = document.getElementById("btn-save-delivery-note-crud");

    const payload = {
        supplier_id: document.getElementById("crud-note-supplier-id")?.value?.trim(),
        receiver_id: document.getElementById("crud-note-receiver-id")?.value?.trim(),
        delivery_reference_number: document.getElementById("crud-note-ref")?.value?.trim(),
        delivery_date: document.getElementById("crud-note-date")?.value,
        delivery_base_amount: parseFloat(document.getElementById("crud-note-tax-base")?.value) || 0,
        vat_percentage: parseFloat(document.getElementById("crud-note-vat-pct")?.value) || 0,
        vat_amount: parseFloat(document.getElementById("crud-note-vat-total")?.value) || 0,
        total: parseFloat(document.getElementById("crud-note-total-amount")?.value) || 0
    };

    try {
        if (btn) {
            btn.innerText = "Guardando...";
            btn.disabled = true;
        }

        if (!UUID_REGEX.test(payload.supplier_id) || !UUID_REGEX.test(payload.receiver_id)) {
            return showDeliveryNoteModalError("Los identificadores de empresa proveedora y receptora deben ser UUID válidos.");
        }
        const amountErr = validateAmounts(payload.delivery_base_amount, payload.vat_percentage, payload.vat_amount, payload.total);
        if (amountErr) return showDeliveryNoteModalError(amountErr);

        const url = isEdit ? `/api/notes/${deliveryId}` : "/api/notes";
        const method = isEdit ? "PUT" : "POST";

        const res = await fetch(url, {
            method,
            headers: getAuthHeaders("application/json"),
            body: JSON.stringify(payload)
        });

        if (!res.ok) {
            throw new Error(await extractErrorMessage(res, "No se pudo guardar el albarán."));
        }

        closeDeliveryNoteCrudModal();
        refreshDashboardViews({
            resetDocuments: false,
            deliveryNotes: true,
            resetDeliveryNotes: !isEdit,
            exportPreview: true
        });
    } catch (error) {
        showDeliveryNoteModalError(error.message);
    } finally {
        if (btn) {
            btn.innerText = "Guardar Albarán";
            btn.disabled = false;
        }
    }
};

window.closeConfirmDeleteRecordModal = function() {
    document.getElementById("modal-confirm-delete-record")?.classList.add("hidden");
};

function openConfirmDeleteRecord({ title, typeText, name, warningText, onConfirm }) {
    const modal = document.getElementById("modal-confirm-delete-record");
    const titleEl = document.getElementById("delete-record-title");
    const typeEl = document.getElementById("delete-record-type");
    const nameEl = document.getElementById("delete-record-name");
    const warningEl = document.getElementById("delete-record-warning");
    const btnConfirm = document.getElementById("btn-confirm-delete-record");

    if (!modal || !btnConfirm) return;

    if (titleEl) titleEl.innerHTML = `<span>⚠️</span> ${escapeHtml(title)}`;
    if (typeEl) typeEl.textContent = typeText;
    if (nameEl) nameEl.textContent = `"${name}"`;
    if (warningEl) warningEl.textContent = warningText;

    btnConfirm.disabled = false;
    btnConfirm.textContent = "Eliminar Definitivamente";

    btnConfirm.onclick = async () => {
        btnConfirm.disabled = true;
        btnConfirm.textContent = "Eliminando...";
        try {
            await onConfirm();
        } finally {
            btnConfirm.disabled = false;
            btnConfirm.textContent = "Eliminar Definitivamente";
        }
    };

    resetModalPosition("modal-confirm-delete-record");
    modal.classList.remove("hidden");
}

window.deleteInvoice = function(invoiceId, invoiceNumber) {
    if (!invoiceId) return;

    openConfirmDeleteRecord({
        title: "Confirmar Eliminación de Factura",
        typeText: "la factura",
        name: invoiceNumber,
        warningText: "Se eliminará la factura y todas sus líneas de detalle asociadas. El archivo documental original en 'Mis Documentos' se conservará.",
        onConfirm: async () => {
            try {
                const res = await fetch(`/api/invoices/${encodeURIComponent(invoiceId)}`, {
                    method: "DELETE",
                    headers: getAuthHeaders(null)
                });

                if (!res.ok) {
                    throw new Error(await extractErrorMessage(res, "No se pudo eliminar la factura."));
                }

                closeConfirmDeleteRecordModal();
                refreshDashboardViews({
                    resetDocuments: false,
                    invoices: true,
                    resetInvoices: false,
                    exportPreview: true
                });
                showDashboardNotice(
                    "Factura Eliminada",
                    `La factura "${invoiceNumber}" y sus líneas de detalle han sido eliminadas correctamente.`,
                    "ok"
                );
            } catch (error) {
                closeConfirmDeleteRecordModal();
                showDashboardNotice("Error al eliminar factura", error.message, "error");
            }
        }
    });
};

window.deleteDeliveryNote = function(deliveryId, refNumber) {
    if (!deliveryId) return;

    openConfirmDeleteRecord({
        title: "Confirmar Eliminación de Albarán",
        typeText: "el albarán",
        name: refNumber,
        warningText: "Se eliminará el registro del albarán en la base de datos. El archivo documental original en 'Mis Documentos' se conservará.",
        onConfirm: async () => {
            try {
                const res = await fetch(`/api/notes/${encodeURIComponent(deliveryId)}`, {
                    method: "DELETE",
                    headers: getAuthHeaders(null)
                });

                if (!res.ok) {
                    throw new Error(await extractErrorMessage(res, "No se pudo eliminar el albarán."));
                }

                closeConfirmDeleteRecordModal();
                refreshDashboardViews({
                    resetDocuments: false,
                    deliveryNotes: true,
                    resetDeliveryNotes: false,
                    exportPreview: true
                });
                showDashboardNotice(
                    "Albarán Eliminado",
                    `El albarán "${refNumber}" ha sido eliminado correctamente.`,
                    "ok"
                );
            } catch (error) {
                closeConfirmDeleteRecordModal();
                showDashboardNotice("Error al eliminar albarán", error.message, "error");
            }
        }
    });
};

window.openUnifiedIngestionModal = function() {
    if (!canUploadDocuments()) {
        showDashboardNotice("Acceso de solo lectura", "Tu rol actual no tiene permisos para subir documentos.", "warning");
        return;
    }
    resetModalPosition("modal-unified-ingestion");
    document.getElementById("modal-unified-ingestion")?.classList.remove("hidden");
};

window.closeUnifiedIngestionModal = function() {
    document.getElementById("modal-unified-ingestion")?.classList.add("hidden");
};

window.handleUnifiedFilesSelected = function(event) {
    if (event.target.files && event.target.files.length > 0) {
        startSmartIngestion(Array.from(event.target.files));
    }
};

window.handleSingleCameraSelected = function(event) {
    if (event.target.files && event.target.files.length > 0) {
        startSmartIngestion([event.target.files[0]]);
        event.target.value = "";
    }
};

// ==========================================
// PREVIEW AND SECURE EXPORT
// ==========================================

function buildExportParams(formatOverride = null) {
    const format = formatOverride || document.querySelector('input[name="export-format"]:checked')?.value || "csv";
    const startDate = document.getElementById("export-start-date")?.value || "";
    const endDate = document.getElementById("export-end-date")?.value || "";
    const cif = document.getElementById("export-tax-id")?.value?.trim() || "";
    const uiType = document.getElementById("export-doc-type")?.value || "FACTURA";

    const entityType = uiType === "ALBARAN" ? "delivery_notes" : "invoices";

    const params = new URLSearchParams({
        format: format,
        entity_type: entityType
    });
    if (startDate) params.append('start_date', startDate);
    if (endDate) params.append('end_date', endDate);
    if (cif) params.append('cif', cif);

    return params;
}

function extractPreviewRows(jsonRes) {
    if (Array.isArray(jsonRes)) return jsonRes;
    if (!jsonRes || typeof jsonRes !== 'object') return [];
    const keys = ['data', 'items', 'preview', 'rows', 'records', 'results', 'invoices', 'delivery_notes'];
    for (const key of keys) {
        if (Array.isArray(jsonRes[key])) return jsonRes[key];
    }
    return Object.values(jsonRes).find(v => Array.isArray(v)) || [];
}

window.loadExportPreview = async function() {
    const startDate = document.getElementById("export-start-date")?.value || "";
    const endDate = document.getElementById("export-end-date")?.value || "";
    const dateErr = validateDateRange(startDate, endDate, "Exportación");
    if (dateErr) {
        showDashboardNotice("Rango de fechas inválido", dateErr, "warning");
        return;
    }

    const params = buildExportParams('preview');
    const btnPreview = document.getElementById('btn-preview');
    const previewContainer = document.getElementById('preview-container');
    const previewBody = document.getElementById('preview-body');

    try {
        if (btnPreview) {
            btnPreview.innerText = "⏳ Cargando...";
            btnPreview.disabled = true;
        }

        const res = await fetch(`/api/documents/export?${params.toString()}`, {
            headers: getAuthHeaders()
        });

        if (!res.ok) {
            throw new Error(await extractErrorMessage(res, "Error al obtener la previsualización."));
        }

        const jsonRes = await res.json();
        const data = extractPreviewRows(jsonRes);

        if (previewBody) {
            previewBody.innerHTML = '';
            if (data.length === 0) {
                previewBody.innerHTML = `<tr><td colspan="5" class="px-6 py-6 text-center text-sm text-gray-500">No se encontraron registros confirmados con estos filtros.</td></tr>`;
            } else {
                data.forEach(item => {
                    const docNum = escapeHtml(
                        item.Document_Number || item.Delivery_Reference_Number || item.Numero_Documento ||
                        item.invoice_number || item.delivery_reference_number || item.document_id || '—'
                    );
                    const emitter = escapeHtml(
                        item.Emitter_Business_Name || item.Supplier_Business_Name || item.Razon_Social_Emisor ||
                        item.emitter_name || item.supplier_name || '—'
                    );
                    const cif = escapeHtml(
                        item.Emitter_CIF || item.Supplier_CIF || item.CIF_Emisor ||
                        item.emitter_cif || item.supplier_cif || '—'
                    );
                    const dateStr = escapeHtml(
                        item.Issue_Date || item.Delivery_Date || item.Fecha_Emision ||
                        item.invoice_date || item.delivery_date || '—'
                    );
                    const totalVal = Number(item.Total ?? item.total ?? item.importe_total ?? 0);

                    const tr = document.createElement('tr');
                    tr.className = "hover:bg-slate-50 transition-colors";
                    tr.innerHTML = `
                        <td class="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900">${docNum}</td>
                        <td class="px-6 py-4 whitespace-nowrap text-sm text-gray-600">${emitter}</td>
                        <td class="px-6 py-4 whitespace-nowrap text-sm font-mono text-gray-500">${cif}</td>
                        <td class="px-6 py-4 whitespace-nowrap text-sm text-gray-500">${dateStr}</td>
                        <td class="px-6 py-4 whitespace-nowrap text-sm text-right font-semibold text-gray-900">${isNaN(totalVal) ? '0.00' : totalVal.toFixed(2)} €</td>
                    `;
                    previewBody.appendChild(tr);
                });
            }
        }

        if (previewContainer) previewContainer.classList.remove('hidden');
    } catch (error) {
        showDashboardNotice("Fallo al previsualizar", error.message, "error");
    } finally {
        if (btnPreview) {
            btnPreview.innerText = "👁️ Ver Previsualización";
            btnPreview.disabled = false;
        }
    }
};

function initPreview() {
    const btnPreview = document.getElementById('btn-preview');
    if (btnPreview) {
        btnPreview.addEventListener('click', loadExportPreview);
    }
}

window.executeExport = async function() {
    const startDate = document.getElementById("export-start-date")?.value || "";
    const endDate = document.getElementById("export-end-date")?.value || "";
    const dateErr = validateDateRange(startDate, endDate, "Exportación");
    if (dateErr) {
        showDashboardNotice("Rango de fechas inválido", dateErr, "warning");
        return;
    }

    const format = document.querySelector('input[name="export-format"]:checked')?.value || "csv";
    const params = buildExportParams(format);
    const extensions = { csv: "csv", excel: "xlsx", json: "json", zip: "zip" };

    try {
        const res = await fetch(`/api/documents/export?${params.toString()}`, {
            headers: getAuthHeaders(null)
        });

        if (!res.ok) {
            throw new Error(await extractErrorMessage(res, "Error al generar el archivo de exportación."));
        }

        const disposition = res.headers.get("Content-Disposition") || "";
        const matchFilename = disposition.match(/filename="?([^"]+)"?/i);
        const filename = matchFilename
            ? matchFilename[1]
            : `exportacion_io_moon_${new Date().toISOString().slice(0, 10)}.${extensions[format] || format}`;

        const blob = await res.blob();
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        a.remove();
        window.URL.revokeObjectURL(url);

    } catch (error) {
        showDashboardNotice("Fallo en la exportación", error.message, "error");
    }
};

// ==========================================
// HISTORICAL DOCUMENTS LIST (GET /api/documents)
// ==========================================

const documentsState = {
    skip: 0,
    limit: 20,
    total: 0
};

window.changeDocumentsPage = function(delta) {
    const nextSkip = documentsState.skip + delta * documentsState.limit;
    if (nextSkip < 0 || nextSkip >= documentsState.total) return;
    documentsState.skip = nextSkip;
    loadDocumentsList(false);
};

window.loadDocumentsList = async function(resetPage = false) {
    if (resetPage) documentsState.skip = 0;

    const tbody = document.getElementById('documents-list-body');
    if (!tbody) return;

    if (window.UI && typeof window.UI.Spinner === 'function') {
        tbody.textContent = '';
        const tr = document.createElement('tr');
        const td = document.createElement('td');
        td.colSpan = 6;
        td.className = 'px-6 py-6 text-center';
        td.appendChild(window.UI.Spinner({ size: 'sm', text: 'Cargando documentos...' }));
        tr.appendChild(td);
        tbody.appendChild(tr);
    } else {
        tbody.innerHTML = `<tr><td colspan="6" class="px-6 py-6 text-center text-sm text-gray-500">Cargando documentos...</td></tr>`;
    }

    const search = document.getElementById("doc-filter-search")?.value?.trim() || "";
    const docType = document.getElementById("doc-filter-type")?.value || "";
    const status = document.getElementById("doc-filter-status")?.value || "";

    const params = new URLSearchParams({
        skip: String(documentsState.skip),
        limit: String(documentsState.limit),
        sort_by: "received_at",
        sort_order: "desc"
    });
    if (search) params.append("search_term", search);
    if (docType) params.append("document_type", docType);
    if (status) params.append("status", status);

    try {
        const res = await fetch(`/api/documents?${params.toString()}`, {
            headers: getAuthHeaders()
        });

        if (!res.ok) {
            const msg = await extractErrorMessage(res, "No se pudieron recuperar los registros.");
            tbody.innerHTML = `<tr><td colspan="6" class="px-6 py-6 text-center text-sm text-red-500">${escapeHtml(msg)}</td></tr>`;
            return;
        }

        const jsonRes = await res.json();
        const data = Array.isArray(jsonRes) ? jsonRes : (jsonRes.items || []);
        documentsState.total = Number(jsonRes.total ?? data.length);

        const currentPage = Math.floor(documentsState.skip / documentsState.limit) + 1;
        const totalPages = Math.max(1, Math.ceil(documentsState.total / documentsState.limit));
        const pageInfo = document.getElementById("doc-page-info");
        if (pageInfo) pageInfo.innerText = `Página ${currentPage} de ${totalPages} (${documentsState.total} docs)`;

        const btnPrev = document.getElementById("doc-btn-prev");
        const btnNext = document.getElementById("doc-btn-next");
        if (btnPrev) btnPrev.disabled = documentsState.skip <= 0;
        if (btnNext) btnNext.disabled = documentsState.skip + documentsState.limit >= documentsState.total;

        if (data.length === 0) {
            if (window.UI && typeof window.UI.EmptyState === 'function') {
                tbody.textContent = '';
                const tr = document.createElement('tr');
                const td = document.createElement('td');
                td.colSpan = 6;
                td.appendChild(window.UI.EmptyState({
                    title: 'No hay documentos registrados actualmente.',
                    subtitle: canUploadDocuments()
                        ? 'Sube una factura o albarán para comenzar.'
                        : 'No tienes documentos disponibles para consultar.',
                    icon: 'upload'
                }));
                tr.appendChild(td);
                tbody.appendChild(tr);
            } else {
                tbody.innerHTML = `<tr><td colspan="6" class="px-6 py-6 text-center text-sm text-gray-500">No hay documentos registrados actualmente.</td></tr>`;
            }
            return;
        }

        const statusBadgeMap = {
            COMPLETED: 'bg-emerald-100 text-emerald-800',
            EXTRACTED: 'bg-indigo-100 text-indigo-800',
            IN_PROGRESS: 'bg-amber-100 text-amber-800',
            PENDING: 'bg-gray-100 text-gray-700',
            ERROR: 'bg-red-100 text-red-800'
        };

        const isWriter = canWriteDocuments();

        tbody.innerHTML = '';
        data.forEach(doc => {
            const docId = doc.document_id || doc.id;
            const filename = doc.filename || doc.nombre_archivo || 'Documento';
            const safeFilename = escapeHtml(filename);
            const reference = escapeHtml(doc.reference || 'Sin asignar');
            const rawType = String(doc.document_type || 'UNKNOWN').toUpperCase();
            const typeLabel = rawType === 'DELIVERY_NOTE' ? 'ALBARÁN' : (rawType === 'INVOICE' ? 'FACTURA' : rawType);
            const dateStr = doc.received_at ? new Date(doc.received_at).toLocaleDateString('es-ES') : '—';
            const docStatus = String(doc.status || 'COMPLETED').toUpperCase();
            const statusClass = statusBadgeMap[docStatus] || 'bg-emerald-100 text-emerald-800';

            const tr = document.createElement('tr');
            tr.className = "hover:bg-slate-50 transition-colors";
            tr.innerHTML = `
                <td class="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900">${safeFilename}</td>
                <td class="px-6 py-4 whitespace-nowrap text-sm font-mono text-gray-600">${reference}</td>
                <td class="px-6 py-4 whitespace-nowrap text-sm text-gray-500">${escapeHtml(typeLabel)}</td>
                <td class="px-6 py-4 whitespace-nowrap text-sm text-gray-500">${escapeHtml(dateStr)}</td>
                <td class="px-6 py-4 whitespace-nowrap">
                    <span class="px-2 py-1 text-xs font-semibold rounded-full ${statusClass}">${escapeHtml(docStatus)}</span>
                </td>
            `;

            const tdActions = document.createElement('td');
            tdActions.className = "px-6 py-4 whitespace-nowrap text-right text-xs font-semibold space-x-3";

            const btnView = document.createElement('button');
            btnView.type = 'button';
            btnView.className = 'text-indigo-600 hover:text-indigo-900';
            btnView.textContent = 'Ver';
            btnView.addEventListener('click', () => viewAuthenticatedDocument(docId, filename));

            const btnDownload = document.createElement('button');
            btnDownload.type = 'button';
            btnDownload.className = 'text-emerald-600 hover:text-emerald-900';
            btnDownload.textContent = 'Descargar';
            btnDownload.addEventListener('click', () => downloadAuthenticatedDocument(docId, filename));

            tdActions.append(btnView, btnDownload);

            if (isWriter) {
                if (docStatus !== 'COMPLETED') {
                    const btnProcess = document.createElement('button');
                    btnProcess.type = 'button';
                    btnProcess.className = 'text-amber-600 hover:text-amber-800';
                    btnProcess.textContent = 'Procesar';
                    btnProcess.addEventListener('click', () => processPendingDocument(docId, filename, btnProcess));
                    tdActions.appendChild(btnProcess);
                }

                const btnDelete = document.createElement('button');
                btnDelete.type = 'button';
                btnDelete.className = 'text-red-600 hover:text-red-800';
                btnDelete.textContent = 'Eliminar';
                btnDelete.addEventListener('click', () => deleteDocumentWithConfirmation(docId, filename, doc.reference));
                tdActions.appendChild(btnDelete);
            }

            tr.appendChild(tdActions);
            tbody.appendChild(tr);
        });
    } catch (error) {
        console.error("Error loading documents list:", error);
        tbody.innerHTML = `<tr><td colspan="6" class="px-6 py-6 text-center text-sm text-gray-400">Sin registros disponibles.</td></tr>`;
    }
};

// ==========================================
// FINAL REPORT AND DRAGGABLE MODALS
// ==========================================

function resetModalPosition(modalId) {
    const box = document.querySelector(`#${modalId} [data-draggable-modal]`);
    if (box) {
        box.style.transform = "translate(0px, 0px)";
        box.dataset.dragX = "0";
        box.dataset.dragY = "0";
    }
}

function showFinalReport({ title = "Informe Final", total = 0, saved = [], errors = [] }) {
    const modal = document.getElementById("modal-final-report");
    if (!modal) return;

    resetModalPosition("modal-final-report");

    document.getElementById("report-title").innerText = title;
    document.getElementById("report-icon").innerText = errors.length > 0 ? "⚠️" : "✅";
    document.getElementById("report-count-total").innerText = total;
    document.getElementById("report-count-ok").innerText = saved.length;
    document.getElementById("report-count-err").innerText = errors.length;

    const okBlock = document.getElementById("report-block-ok");
    const okList = document.getElementById("report-list-ok");
    if (saved.length > 0) {
        okList.innerHTML = saved.map(item => `
            <li class="flex items-start gap-2 border-b border-emerald-100 pb-2 last:border-b-0 last:pb-0">
                <span class="font-bold text-emerald-600 shrink-0">✓</span>
                <div>
                    <p class="font-semibold text-gray-900">${escapeHtml(item.file)}</p>
                    <p class="text-gray-600">${escapeHtml(item.detail || "Cifrado FLE y guardado")}</p>
                </div>
            </li>
        `).join("");
        okBlock.classList.remove("hidden");
    } else {
        okBlock.classList.add("hidden");
    }

    const errBlock = document.getElementById("report-block-err");
    const errList = document.getElementById("report-list-err");
    if (errors.length > 0) {
        errList.innerHTML = errors.map(item => `
            <li class="flex items-start gap-2 border-b border-red-100 pb-2 last:border-b-0 last:pb-0">
                <span class="font-bold text-red-600 shrink-0">✕</span>
                <div>
                    <p class="font-semibold text-gray-900">${escapeHtml(item.file)}</p>
                    <p class="text-red-700 break-words">${escapeHtml(item.reason)}</p>
                </div>
            </li>
        `).join("");
        errBlock.classList.remove("hidden");
    } else {
        errBlock.classList.add("hidden");
    }

    modal.classList.remove("hidden");
}

window.closeFinalReport = function() {
    document.getElementById("modal-final-report")?.classList.add("hidden");
};

function initDraggableModals() {
    document.querySelectorAll("[data-draggable-modal]").forEach(modalBox => {
        const handle = modalBox.querySelector("[data-drag-handle]");
        if (!handle) return;

        let isDragging = false;
        let startX = 0;
        let startY = 0;
        let offsetX = 0;
        let offsetY = 0;

        handle.addEventListener("pointerdown", (e) => {
            if (e.target.closest("button, input, select, a")) return;
            isDragging = true;
            offsetX = parseFloat(modalBox.dataset.dragX || "0");
            offsetY = parseFloat(modalBox.dataset.dragY || "0");
            startX = e.clientX - offsetX;
            startY = e.clientY - offsetY;
            handle.setPointerCapture(e.pointerId);
        });

        handle.addEventListener("pointermove", (e) => {
            if (!isDragging) return;
            offsetX = e.clientX - startX;
            offsetY = e.clientY - startY;
            modalBox.dataset.dragX = String(offsetX);
            modalBox.dataset.dragY = String(offsetY);
            modalBox.style.transform = `translate(${offsetX}px, ${offsetY}px)`;
        });

        const stopDragging = (e) => {
            if (!isDragging) return;
            isDragging = false;
            if (handle.hasPointerCapture(e.pointerId)) {
                handle.releasePointerCapture(e.pointerId);
            }
        };

        handle.addEventListener("pointerup", stopDragging);
        handle.addEventListener("pointercancel", stopDragging);
    });
}

// ==========================================
// STRUCTURED IMPORT (/api/documents/import)
// ==========================================

window.openStructuredImportModal = function() {
    if (!canWriteDocuments()) {
        showDashboardNotice("Acceso restringido", "Tu rol actual no tiene permisos para importar datos estructurados.", "warning");
        return;
    }
    resetModalPosition("modal-structured-import");
    document.getElementById("struct-import-feedback")?.classList.add("hidden");
    document.getElementById("form-structured-import")?.reset();
    document.getElementById("modal-structured-import")?.classList.remove("hidden");
};

window.closeStructuredImportModal = function() {
    document.getElementById("modal-structured-import")?.classList.add("hidden");
};

window.executeStructuredImport = async function(event) {
    event.preventDefault();

    const entityType = document.getElementById("struct-import-entity")?.value || "invoices";
    const format = document.getElementById("struct-import-format")?.value || "csv";
    const fileInput = document.getElementById("struct-import-file");
    const feedback = document.getElementById("struct-import-feedback");
    const btn = document.getElementById("btn-struct-import");
    const file = fileInput?.files?.[0];

    const showStatus = (msg, ok) => {
        if (!feedback) return;
        feedback.textContent = msg;
        feedback.className = ok
            ? "p-3.5 rounded-xl text-xs border whitespace-pre-line font-medium bg-emerald-50 border-emerald-200 text-emerald-900"
            : "p-3.5 rounded-xl text-xs border whitespace-pre-line font-medium bg-red-50 border-red-200 text-red-800";
        feedback.classList.remove("hidden");
    };

    if (!file) return showStatus("Selecciona un archivo CSV, JSON o XML.", false);
    if (!file.name.toLowerCase().endsWith(`.${format}`)) {
        return showStatus(`La extensión del archivo no coincide con el formato seleccionado (.${format}).`, false);
    }

    const formData = new FormData();
    formData.append("file", file);

    const params = new URLSearchParams({ format, entity_type: entityType });

    try {
        if (btn) { btn.disabled = true; btn.innerText = "Importando..."; }

        const res = await fetch(`/api/documents/import?${params.toString()}`, {
            method: "POST",
            headers: getAuthHeaders(null),
            body: formData
        });

        const data = await res.json().catch(() => ({}));

        if (!res.ok) {
            if (res.status === 422 && data.detail?.errors) {
                const rowDetails = data.detail.errors
                    .slice(0, 10)
                    .map(r => `Fila ${r.row}: ${r.errors.map(e => `${e.field || 'registro'}: ${e.message}`).join(', ')}`)
                    .join('\n');
                throw new Error(`${data.detail.message || 'Errores de validación'}\n${rowDetails}`);
            }
            throw new Error(typeof data.detail === "string" ? data.detail : `Error HTTP ${res.status}`);
        }

        showStatus(`Importación completada: ${data.imported} de ${data.total_records} registros importados.`, true);
        if (entityType === "invoices") loadInvoicesList(true);
        else loadDeliveryNotesList(true);
    } catch (error) {
        showStatus(error.message, false);
    } finally {
        if (btn) { btn.disabled = false; btn.innerText = "Importar Datos"; }
    }
};

// ==========================================
// VIEWER, AUTHENTICATED DOWNLOAD, AND CASCADE DELETE
// ==========================================

let currentViewerObjectUrl = null;

async function fetchDocumentBlob(docId) {
    const id = encodeURIComponent(docId);
    const res = await fetch(`/api/documents/${id}/view`, {
        headers: getAuthHeaders(null)
    });

    if (!res.ok) {
        throw new Error(
            await extractErrorMessage(res, "No se pudo recuperar el archivo descifrado.")
        );
    }

    const contentType = res.headers.get("Content-Type") || "application/octet-stream";
    const disposition = res.headers.get("Content-Disposition") || "";
    const matchName = disposition.match(/filename="?([^"]+)"?/i);
    const blob = await res.blob();

    return {
        blob,
        contentType,
        serverFilename: matchName ? matchName[1] : null
    };
}

window.showDashboardNotice = function(title, message, type = "info") {
    const modal = document.getElementById("modal-dashboard-alert");
    const header = document.getElementById("dashboard-alert-header");
    const titleEl = document.getElementById("dashboard-alert-title");
    const msgEl = document.getElementById("dashboard-alert-message");
    if (!modal || !titleEl || !msgEl) return;

    titleEl.textContent = title;
    msgEl.textContent = message;

    if (header) {
        header.className = type === "error"
            ? "cursor-move select-none flex items-center justify-between px-6 py-4 bg-red-50 border-b border-red-100"
            : (type === "warning"
                ? "cursor-move select-none flex items-center justify-between px-6 py-4 bg-amber-50 border-b border-amber-100"
                : "cursor-move select-none flex items-center justify-between px-6 py-4 bg-emerald-50 border-b border-emerald-100");
    }

    resetModalPosition("modal-dashboard-alert");
    modal.classList.remove("hidden");
};

window.closeDashboardNotice = function() {
    document.getElementById("modal-dashboard-alert")?.classList.add("hidden");
};

window.viewAuthenticatedDocument = async function(docId, filename) {
    if (!docId) return;
    try {
        const { blob, contentType } = await fetchDocumentBlob(docId);

        if (currentViewerObjectUrl) {
            URL.revokeObjectURL(currentViewerObjectUrl);
            currentViewerObjectUrl = null;
        }
        currentViewerObjectUrl = URL.createObjectURL(blob);

        const modal = document.getElementById("modal-document-viewer");
        const titleEl = document.getElementById("doc-viewer-title");
        const container = document.getElementById("doc-viewer-content");
        const btnDownload = document.getElementById("btn-viewer-download");

        if (titleEl) titleEl.textContent = filename;
        if (btnDownload) {
            btnDownload.onclick = () => downloadAuthenticatedDocument(docId, filename);
        }

        if (container) {
            container.innerHTML = "";
            if (contentType.startsWith("image/")) {
                const img = document.createElement("img");
                img.src = currentViewerObjectUrl;
                img.alt = filename;
                img.className = "max-h-full max-w-full object-contain rounded shadow";
                container.appendChild(img);
            } else if (
                contentType === "application/pdf" ||
                contentType.startsWith("text/") ||
                contentType.includes("xml") ||
                contentType.includes("json")
            ) {
                const iframe = document.createElement("iframe");
                iframe.src = currentViewerObjectUrl;
                iframe.title = filename;
                iframe.className = "w-full h-full bg-white rounded";
                container.appendChild(iframe);
            } else {
                const notice = document.createElement("div");
                notice.className = "text-center text-white space-y-3 p-6";
                notice.innerHTML = `<p class="text-sm">Vista previa directa no disponible para <code>${escapeHtml(contentType)}</code>.</p>`;
                const btn = document.createElement("button");
                btn.type = "button";
                btn.className = "px-4 py-2 bg-indigo-600 hover:bg-indigo-700 rounded-lg text-xs font-semibold";
                btn.textContent = "Descargar archivo";
                btn.addEventListener("click", () => downloadAuthenticatedDocument(docId, filename));
                notice.appendChild(btn);
                container.appendChild(notice);
            }
        }

        resetModalPosition("modal-document-viewer");
        modal?.classList.remove("hidden");
    } catch (error) {
        showDashboardNotice("No se pudo abrir el documento", error.message, "error");
    }
};

window.closeDocumentViewer = function() {
    document.getElementById("modal-document-viewer")?.classList.add("hidden");
    const container = document.getElementById("doc-viewer-content");
    if (container) container.innerHTML = "";
    if (currentViewerObjectUrl) {
        URL.revokeObjectURL(currentViewerObjectUrl);
        currentViewerObjectUrl = null;
    }
};

window.downloadAuthenticatedDocument = async function(docId, filename) {
    if (!docId) return;
    try {
        const { blob, serverFilename } = await fetchDocumentBlob(docId);
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = serverFilename || filename || "documento";
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
    } catch (error) {
        showDashboardNotice("Error al descargar el archivo", error.message, "error");
    }
};

window.closeConfirmDeleteDocModal = function() {
    document.getElementById("modal-confirm-delete-doc")?.classList.add("hidden");
};

window.deleteDocumentWithConfirmation = function(docId, filename, reference) {
    if (!docId) return;

    const modal = document.getElementById("modal-confirm-delete-doc");
    const nameEl = document.getElementById("delete-doc-name");
    const refEl = document.getElementById("delete-doc-ref");
    const btnConfirm = document.getElementById("btn-confirm-delete-doc");

    if (!modal || !btnConfirm) return;

    if (nameEl) nameEl.textContent = `"${filename}"`;
    if (refEl) refEl.textContent = reference ? ` (Expediente: ${reference})` : "";

    btnConfirm.disabled = false;
    btnConfirm.textContent = "Eliminar Definitivamente";

    btnConfirm.onclick = async () => {
        btnConfirm.disabled = true;
        btnConfirm.textContent = "Eliminando...";

        try {
            const res = await fetch(`/api/documents/${encodeURIComponent(docId)}`, {
                method: "DELETE",
                headers: getAuthHeaders()
            });

            if (res.status === 202) {
                const data = await res.json().catch(() => ({}));
                closeConfirmDeleteDocModal();
                showDashboardNotice(
                    "Borrado Programado (HTTP 202)",
                    data.detail || data.message ||
                    "El registro documental se ha eliminado y la limpieza física del archivo ha quedado programada para reintento en segundo plano.",
                    "warning"
                );
            } else if (!res.ok) {
                throw new Error(await extractErrorMessage(res, "No se pudo eliminar el documento."));
            } else {
                closeConfirmDeleteDocModal();
                showDashboardNotice(
                    "Documento Eliminado",
                    `El archivo "${filename}" y sus registros vinculados en cascada han sido eliminados correctamente.`,
                    "ok"
                );
            }

            loadDocumentsList(false);
            loadInvoicesList(false);
            loadDeliveryNotesList(false);
        } catch (error) {
            closeConfirmDeleteDocModal();
            showDashboardNotice("Error al eliminar documento", error.message, "error");
        }
    };

    resetModalPosition("modal-confirm-delete-doc");
    modal.classList.remove("hidden");
};

const ALLOWED_EXTENSIONS = new Set([
    "pdf", "png", "jpg", "jpeg", "webp", "tif", "tiff",
    "csv", "xlsx", "xls", "ods", "docx", "doc", "odt", "rtf", "txt", "xml", "json"
]);
const MAX_UPLOAD_BYTES = 10 * 1024 * 1024; // 10 MiB

function validateUploadFile(file) {
    if (!file) return "Archivo no válido.";
    if (file.size === 0) return "El archivo está vacío (0 bytes).";
    if (file.size > MAX_UPLOAD_BYTES) return "El archivo supera el límite de 10 MB.";
    const ext = file.name.split(".").pop()?.toLowerCase() || "";
    if (!ALLOWED_EXTENSIONS.has(ext)) {
        return `Extensión .${ext || "desconocida"} no permitida.`;
    }
    return null;
}

async function detectStructuredImport(file) {
    const ext = file.name.split(".").pop()?.toLowerCase();
    if (!["csv", "json", "xml"].includes(ext)) {
        return null; // Not structured -> AI document pipeline
    }

    // Read only the first 4 KB in the browser to inspect headers/keys
    const sample = (await file.slice(0, 4096).text()).toLowerCase();

    if (sample.includes("invoice_number") && sample.includes("emitter_cif")) {
        return { format: ext, entityType: "invoices" };
    }
    if (sample.includes("delivery_reference_number") && sample.includes("supplier_cif")) {
        return { format: ext, entityType: "delivery_notes" };
    }

    return null; // Free-form CSV/JSON/XML -> route through AI extraction
}

function translateImportReason(text) {
    const raw = String(text || "");
    const lower = raw.toLowerCase();
    if (
        lower.includes("duplicate") ||
        lower.includes("already exists") ||
        lower.includes("unique") ||
        lower.includes("duplicad") ||
        lower.includes("ya existe")
    ) {
        return `Registro duplicado (ya existe en la base de datos): ${raw}`;
    }
    if (lower.includes("not found") || lower.includes("no existe") || lower.includes("does not exist")) {
        return `Empresa/CIF no registrado en el sistema: ${raw}`;
    }
    return raw;
}

function formatImportError(res, data) {
    const detail = data?.detail;

    if (detail && typeof detail === "object" && !Array.isArray(detail)) {
        const header = translateImportReason(
            detail.message || `Error de validación (HTTP ${res.status})`
        );

        // Locate errors array regardless of the key name used by the backend
        const errorList =
            detail.errors ||
            detail.row_errors ||
            detail.validation_errors ||
            detail.details ||
            Object.values(detail).find(v => Array.isArray(v));

        if (Array.isArray(errorList) && errorList.length > 0) {
            const lines = errorList.slice(0, 8).map(item => {
                if (typeof item === "string") {
                    return `• ${translateImportReason(item)}`;
                }
                const location = item.row !== undefined
                    ? `Fila/Registro ${item.row}`
                    : (item.index !== undefined ? `Registro ${item.index + 1}` : "Registro");

                if (Array.isArray(item.errors)) {
                    const reasons = item.errors
                        .map(e => {
                            const field = e.field || (Array.isArray(e.loc) ? e.loc.slice(-1)[0] : "campo");
                            const msg = translateImportReason(e.message || e.msg || JSON.stringify(e));
                            return `${field}: ${msg}`;
                        })
                        .join("; ");
                    return `• ${location} → ${reasons}`;
                }

                const field = item.field || (Array.isArray(item.loc) ? item.loc.slice(-1)[0] : "");
                const msg = translateImportReason(item.message || item.msg || JSON.stringify(item));
                return `• ${location}${field ? ` (${field})` : ""} → ${msg}`;
            });

            const extra = errorList.length > 8 ? `\n... y ${errorList.length - 8} incidencias más.` : "";
            return `${header}\n${lines.join("\n")}${extra}`;
        }

        // If detail is a flat object without arrays, display its key/value pairs
        const extraEntries = Object.entries(detail)
            .filter(([k]) => k !== "message")
            .map(([k, v]) => `• ${k}: ${translateImportReason(typeof v === "object" ? JSON.stringify(v) : v)}`)
            .join("\n");

        return extraEntries ? `${header}\n${extraEntries}` : header;
    }

    if (Array.isArray(detail)) {
        return detail
            .slice(0, 8)
            .map(e => {
                const path = (e.loc || []).slice(-2).join(".") || "campo";
                return `• ${path}: ${translateImportReason(e.msg || JSON.stringify(e))}`;
            })
            .join("\n");
    }

    if (typeof detail === "string") return translateImportReason(detail);
    return `Error HTTP ${res.status} al importar el archivo.`;
}

async function startSmartIngestion(files) {
    if (!canUploadDocuments()) {
        showDashboardNotice("Acceso de solo lectura", "Tu rol actual no tiene permisos para subir documentos.", "warning");
        return;
    }

    const isWriter = canWriteDocuments();
    const aiDocumentQueue = [];
    const structuredFiles = [];
    const initialErrors = [];

    for (const file of files) {
        const validationError = validateUploadFile(file);
        if (validationError) {
            initialErrors.push({ file: file.name, reason: validationError });
            continue;
        }

        if (isWriter) {
            const structuredTarget = await detectStructuredImport(file);
            if (structuredTarget) {
                structuredFiles.push({ file, ...structuredTarget });
                continue;
            }
            const ext = file.name.split(".").pop()?.toLowerCase();
            if (ext === "xml" || ext === "json" || ext === "csv") {
                initialErrors.push({
                    file: file.name,
                    reason: "El archivo estructurado no contiene los campos requeridos (invoice_number + emitter_cif para facturas, o delivery_reference_number + supplier_cif para albaranes)."
                });
                continue;
            }
        }
        aiDocumentQueue.push(file);
    }

    // Initialize global batch state for the Final Report
    batchState.mode = files.length === 1 ? "single" : "batch";
    batchState.files = aiDocumentQueue;
    batchState.currentIndex = 0;
    batchState.succeeded = 0;
    batchState.saved = [];
    batchState.errors = initialErrors;

    // 1. Process structured files first via POST /api/documents/import
    for (const item of structuredFiles) {
        try {
            const formData = new FormData();
            formData.append("file", item.file);

            const params = new URLSearchParams({
                format: item.format,
                entity_type: item.entityType
            });

            const res = await fetch(`/api/documents/import?${params.toString()}`, {
                method: "POST",
                headers: getAuthHeaders(null),
                body: formData
            });

            const data = await res.json().catch(() => ({}));
            if (!res.ok) {
                throw new Error(formatImportError(res, data));
            }

            batchState.succeeded++;
            batchState.saved.push({
                file: item.file.name,
                detail: `Importación masiva (${item.entityType}): ${data.imported} de ${data.total_records} registros`
            });
        } catch (err) {
            batchState.errors.push({ file: item.file.name, reason: err.message });
        }
    }

    if (structuredFiles.length > 0) {
        loadInvoicesList(true);
        loadDeliveryNotesList(true);
    }

    // 2. Continue with AI document queue (PDFs, images, etc.) or show Final Report
    processNextBatchFile();
}
