/**
 * IO_moon - Settings and DevOps Diagnostics Controller
 * File: js/setting.js
 */

function getAuthHeaders(extra = {}) {
    const token = sessionStorage.getItem('access_token');
    return {
        ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
        ...extra
    };
}

document.addEventListener('DOMContentLoaded', async () => {
    // 1. Access Control: Administrators only
    if (typeof verifyAccess === 'function') {
        const user = await verifyAccess(true);
        if (!user) return;
    }

    // =========================================================================
    // 2. DEVOPS DIAGNOSTICS (PIPELINE & HEALTH CHECKS)
    // =========================================================================

    // Test 1: Ping /api/healthy_system/ready
    const btnTestApi = document.getElementById('test-api-btn');
    if (btnTestApi) {
        btnTestApi.addEventListener('click', async (e) => {
            const responseDiv = document.getElementById('api-response');
            e.target.disabled = true;
            e.target.innerText = "Pinging...";
            if (responseDiv) {
                responseDiv.classList.remove('hidden');
                responseDiv.innerHTML = 'Enviando petición a /api/healthy_system/ready...';
            }

            try {
                const response = await fetch('/api/healthy_system/ready', {
                    headers: getAuthHeaders({ 'Accept': 'application/json' })
                });
                const data = await response.json();
                if (response.ok) {
                    if (responseDiv) {
                        responseDiv.innerHTML = `<span class="text-green-400">${response.status} OK</span>\n\n${JSON.stringify(data, null, 2)}`;
                    }
                } else {
                    if (responseDiv) {
                        responseDiv.innerHTML = `<span class="text-red-400">HTTP ${response.status}:</span>\n${JSON.stringify(data, null, 2)}`;
                    }
                }
            } catch (error) {
                if (responseDiv) {
                    responseDiv.innerHTML = `<span class="text-red-400">Error:</span>\n${escapeHtmlBackup(error.message)}`;
                }
            } finally {
                e.target.disabled = false;
                e.target.innerText = "Ping /health";
            }
        });
    }

    // Test 2: File Upload and Antivirus
    const btnScan = document.getElementById('btn-scan-file');
    const btnUpload = document.getElementById('btn-upload-file');
    const inputScan = document.getElementById('input-scan-file');
    const inputUpload = document.getElementById('input-upload-file');
    const uploadResponseDiv = document.getElementById('upload-response');

    if (btnScan && inputScan) btnScan.addEventListener('click', () => inputScan.click());
    if (btnUpload && inputUpload) btnUpload.addEventListener('click', () => inputUpload.click());

    const handleDevOpsUpload = async (event) => {
        const file = event.target.files[0];
        if (!file) return;
		const fileError = validateUploadFile(file);
		if (fileError) {
			if (uploadResponseDiv) {
				uploadResponseDiv.classList.remove('hidden');
				uploadResponseDiv.textContent = `Validación fallida: ${fileError}`;
			}
			event.target.value = "";
			return;
		}

        const isScan = event.target.id === 'input-scan-file';
        const originalBtnText = isScan ? "📸 Escanear" : "📁 Subir";
        const activeBtn = isScan ? btnScan : btnUpload;

        const formData = new FormData();
        formData.append("file", file);

        if (btnScan) btnScan.disabled = true;
        if (btnUpload) btnUpload.disabled = true;
        if (activeBtn) activeBtn.innerText = "Procesando...";

        if (uploadResponseDiv) {
            uploadResponseDiv.classList.remove('hidden');
            uploadResponseDiv.innerHTML = `Uploading ${file.name} to /api/documents/upload...`;
        }

        try {
            const response = await fetch('/api/documents/upload', {
                method: 'POST',
                headers: getAuthHeaders(),
                body: formData
            });
            const data = await response.json();

            if (response.ok) {
                if (uploadResponseDiv) {
                    uploadResponseDiv.innerHTML = `<span class="text-purple-400">Safe & Stored!</span>\n\n${JSON.stringify(data, null, 2)}`;
                }
                const aiInput = document.getElementById('ai-file-id');
                if (aiInput && data.file_id) {
                    aiInput.value = data.file_id;
                    aiInput.classList.add('ring-2', 'ring-purple-500', 'bg-purple-50');
                    setTimeout(() => aiInput.classList.remove('ring-2', 'ring-purple-500', 'bg-purple-50'), 800);
                }
            } else {
                if (uploadResponseDiv) {
                    uploadResponseDiv.innerHTML = `<span class="text-red-400">HTTP ${response.status}:</span>\n${escapeHtmlBackup(JSON.stringify(data.detail || data))}`;
                }
            }
        } catch (error) {
            if (uploadResponseDiv) {
                uploadResponseDiv.innerHTML = `<span class="text-red-400">Network Error:</span>\n${escapeHtmlBackup(error.message)}`;
            }
        } finally {
            if (btnScan) btnScan.disabled = false;
            if (btnUpload) btnUpload.disabled = false;
            if (activeBtn) activeBtn.innerText = originalBtnText;
            event.target.value = "";
        }
    };

    if (inputScan) inputScan.addEventListener('change', handleDevOpsUpload);
    if (inputUpload) inputUpload.addEventListener('change', handleDevOpsUpload);

    // Test 3: AI Inference and persistence
    let devopsExtractedData = null;
    const btnTestAi = document.getElementById('test-ai-btn');
    const btnSaveDbDevops = document.getElementById('btn-save-db');

    if (btnTestAi) {
        btnTestAi.addEventListener('click', async (e) => {
            const responseDiv = document.getElementById('ai-response');
            const fileId = document.getElementById('ai-file-id')?.value.trim();

            if (!fileId) {
                alert("Por favor, introduce primero un UUID de documento válido.");
                return;
            }

            e.target.disabled = true;
            e.target.innerText = "Razonando...";
            if (responseDiv) {
                responseDiv.classList.remove('hidden');
                responseDiv.innerHTML = `Iniciando análisis multimodal para ${fileId}...`;
            }
            if (btnSaveDbDevops) btnSaveDbDevops.classList.add('hidden');

            try {
                const response = await fetch(`/api/documents/${fileId}/extract`, {
                    method: 'POST',
                    headers: getAuthHeaders({ 'Accept': 'application/json' })
                });
                const data = await response.json();

                if (response.ok) {
                    const extracted = data.data || data;
                    if (responseDiv) {
                        responseDiv.innerHTML = `<span class="text-orange-400">✅ Extracción Completada:</span>\n\n${JSON.stringify(extracted, null, 2)}`;
                    }
                    devopsExtractedData = extracted;
                    if (btnSaveDbDevops) btnSaveDbDevops.classList.remove('hidden');
                } else {
                    if (responseDiv) responseDiv.innerHTML = `<span class="text-red-400">Error:</span>\n${JSON.stringify(data.detail || data)}`;
                }
            } catch (error) {
                if (responseDiv) responseDiv.innerHTML = `<span class="text-red-400">Error de red:</span>\n${escapeHtmlBackup(error.message)}`;
            } finally {
                e.target.disabled = false;
                e.target.innerText = "Extraer Datos IA";
            }
        });
    }

    if (btnSaveDbDevops) {
        btnSaveDbDevops.addEventListener('click', async (e) => {
            const fileId = document.getElementById('ai-file-id')?.value.trim();
            if (!fileId || !devopsExtractedData) return;

            e.target.disabled = true;
            e.target.innerText = "Cifrando e Insertando...";

            let cleanDate = devopsExtractedData.document_date || devopsExtractedData.fecha_emision || new Date().toISOString().split('T')[0];
            if (typeof cleanDate === 'string') {
                const match = cleanDate.match(/^(\d{1,2})[\/\-](\d{1,2})[\/\-](\d{4})$/);
                if (match) {
                    cleanDate = `${match[3]}-${match[2].padStart(2, '0')}-${match[1].padStart(2, '0')}`;
                }
            }

            const rawType = String(devopsExtractedData.document_type || devopsExtractedData.tipo_documento || "INVOICE").toUpperCase();
            const documentType = rawType.includes("ALBARAN") || rawType === "DELIVERY_NOTE" ? "DELIVERY_NOTE" : "INVOICE";

            const baseAmount = parseFloat(devopsExtractedData.document_base_amount ?? devopsExtractedData.base_imponible);
            const vatAmount = parseFloat(devopsExtractedData.vat_amount ?? devopsExtractedData.iva_total);
            const totalAmount = parseFloat(devopsExtractedData.total ?? devopsExtractedData.importe_total);

            const sanitizedPayload = {
                document_type: documentType,
                document_id: devopsExtractedData.document_id || devopsExtractedData.numero_documento || "S/N",
                emitter_cif: devopsExtractedData.emitter_cif || devopsExtractedData.emisor_cif || "DESCONOCIDO",
                emitter_name: devopsExtractedData.emitter_name || devopsExtractedData.emisor_nombre || "Desconocido",
                receiver_cif: devopsExtractedData.receiver_cif || devopsExtractedData.receptor_cif || "DESCONOCIDO",
                receiver_name: devopsExtractedData.receiver_name || devopsExtractedData.receptor_nombre || "Desconocido",
                document_date: cleanDate,
                document_base_amount: isNaN(baseAmount) ? 0.0 : baseAmount,
                vat_percentage: 21.0,
                vat_amount: isNaN(vatAmount) ? 0.0 : vatAmount,
                total: isNaN(totalAmount) ? 0.0 : totalAmount
            };

            try {
                const response = await fetch(`/api/documents/${fileId}/save`, {
                    method: 'POST',
                    headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
                    body: JSON.stringify(sanitizedPayload)
                });

                const data = await response.json();

                if (response.ok) {
                    alert("✅ Guardado unitario y cifrado FLE completado con éxito.");
                    e.target.classList.add('hidden');
                } else {
                    alert(`❌ Error del servidor: ${JSON.stringify(data.detail || data)}`);
                }
            } catch (error) {
                alert(`❌ Error de conexión: ${error.message}`);
            } finally {
                e.target.disabled = false;
                e.target.innerText = "💾 Guardar en BD";
            }
        });
    }

    // Notice on general settings form (/api/settings/all does not exist in backend)
    const formSettings = document.getElementById('form-settings');
    const alertBox = document.getElementById('settings-alert');
    if (formSettings) {
        formSettings.addEventListener('submit', (e) => {
            e.preventDefault();
            if (alertBox) {
                alertBox.innerText = "Aviso: El guardado global (/api/settings/all) no está expuesto en esta versión del backend.";
                alertBox.className = "p-4 rounded-lg text-sm bg-amber-50 border border-amber-200 text-amber-800";
                alertBox.classList.remove('hidden');
            }
        });
    }
});

// =========================================================================
// 3. ON-DEMAND BACKUP MANAGEMENT (/api/backups)
// =========================================================================

function escapeHtmlBackup(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function formatByteSize(bytes) {
    const num = Number(bytes || 0);
    if (num < 1024) return `${num} B`;
    if (num < 1024 * 1024) return `${(num / 1024).toFixed(1)} KB`;
    return `${(num / (1024 * 1024)).toFixed(2)} MB`;
}

function showBackupFeedback(message, type = "info") {
    const box = document.getElementById("backup-feedback");
    if (!box) return;
    const styles = {
        success: "bg-emerald-50 border-emerald-200 text-emerald-900",
        error: "bg-red-50 border-red-200 text-red-800",
        warning: "bg-amber-50 border-amber-200 text-amber-900",
        info: "bg-indigo-50 border-indigo-200 text-indigo-900"
    };
    box.className = `p-3.5 rounded-xl text-xs sm:text-sm border font-medium whitespace-pre-line ${styles[type] || styles.info}`;
    box.innerText = message;
    box.classList.remove("hidden");
}

function hideBackupFeedback() {
    document.getElementById("backup-feedback")?.classList.add("hidden");
}

window.openBackupsModal = function() {
    hideBackupFeedback();
    const box = document.querySelector("#modal-backup-management [data-draggable-modal]");
    if (box) {
        box.style.transform = "translate(0px, 0px)";
        box.dataset.dragX = "0";
        box.dataset.dragY = "0";
    }
    document.getElementById("modal-backup-management")?.classList.remove("hidden");
    loadBackupsList();
};

window.closeBackupsModal = function() {
    document.getElementById("modal-backup-management")?.classList.add("hidden");
};

window.loadBackupsList = async function() {
    const tbody = document.getElementById("backups-list-body");
    if (!tbody) return;

    tbody.innerHTML = `<tr><td colspan="4" class="px-6 py-6 text-center text-sm text-gray-500">Cargando backups...</td></tr>`;

    try {
        const res = await fetch("/api/backups", {
            headers: getAuthHeaders({ "Accept": "application/json" })
        });

        if (res.status === 404) {
            tbody.innerHTML = `<tr><td colspan="4" class="px-6 py-6 text-center text-sm text-amber-700">Endpoint <code>/api/backups</code> aún no registrado en el backend.</td></tr>`;
            return;
        }

        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            throw new Error(err.detail || `HTTP ${res.status}`);
        }

        const data = await res.json();
        const items = Array.isArray(data) ? data : (data.items || []);
		const maxBackups = Number(data.max_backups || document.getElementById("backup-max-count")?.value || 7);
        const maxInput = document.getElementById("backup-max-count");
        const countBadge = document.getElementById("backup-count-badge");

        if (maxInput && data.max_backups) maxInput.value = maxBackups;
        if (countBadge) countBadge.innerText = `${items.length} / ${maxBackups}`;

        if (items.length === 0) {
            tbody.innerHTML = `<tr><td colspan="4" class="px-6 py-8 text-center text-sm text-gray-500">No hay backups almacenados todavía.</td></tr>`;
            return;
        }

        tbody.innerHTML = "";
        items.forEach(item => {
            const dateStr = item.created_at ? new Date(item.created_at).toLocaleString("es-ES") : "—";
            const size = formatByteSize(item.size_bytes);
            const safeName = escapeHtmlBackup(item.filename);

            const tr = document.createElement("tr");
            tr.className = "hover:bg-slate-50 transition-colors";
            tr.innerHTML = `
				<td class="px-5 py-3.5 whitespace-nowrap text-sm font-mono font-medium text-gray-900">${safeName}</td>
				<td class="px-5 py-3.5 whitespace-nowrap text-sm text-gray-600">${escapeHtmlBackup(dateStr)}</td>
				<td class="px-5 py-3.5 whitespace-nowrap text-sm text-right text-gray-700">${escapeHtmlBackup(size)}</td>
			`;

			const tdActions = document.createElement("td");
			tdActions.className = "px-5 py-3.5 whitespace-nowrap text-right text-xs font-semibold space-x-3";

			const btnDownload = document.createElement("button");
			btnDownload.type = "button";
			btnDownload.className = "text-indigo-600 hover:text-indigo-900";
			btnDownload.textContent = "Descargar";
			btnDownload.addEventListener("click", () => downloadBackup(item.filename));

			const btnDelete = document.createElement("button");
			btnDelete.type = "button";
			btnDelete.className = "text-red-600 hover:text-red-800";
			btnDelete.textContent = "Eliminar";
			btnDelete.addEventListener("click", () => deleteBackup(item.filename));

			tdActions.append(btnDownload, btnDelete);
			tr.appendChild(tdActions);
			tbody.appendChild(tr);
        });
    } catch (error) {
        tbody.innerHTML = `<tr><td colspan="4" class="px-6 py-6 text-center text-sm text-red-600">Error: ${escapeHtmlBackup(error.message)}</td></tr>`;
    }
};

window.runManualBackup = async function() {
    const btn = document.getElementById("btn-run-backup");
    if (btn) {
        btn.disabled = true;
        btn.innerText = "⏳ Generando backup...";
    }
    showBackupFeedback("Ejecutando volcado de PostgreSQL (pg_dump)...", "info");

    try {
        const res = await fetch("/api/backups", {
            method: "POST",
            headers: getAuthHeaders({ "Accept": "application/json" })
        });

        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            throw new Error(data.detail || `Error generando backup (HTTP ${res.status})`);
        }

        const name = data.filename || "snapshot generado";
        const size = data.size_bytes ? ` (${formatByteSize(data.size_bytes)})` : "";
        showBackupFeedback(`✅ Backup creado correctamente: ${name}${size}`, "success");
        await loadBackupsList();
    } catch (error) {
        showBackupFeedback(`⚠️ No se pudo crear el backup: ${error.message}`, "error");
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.innerText = "⚡ Crear Backup Ahora";
        }
    }
};

window.downloadBackup = async function(filename) {
    try {
        const res = await fetch(`/api/backups/${encodeURIComponent(filename)}/download`, {
            headers: getAuthHeaders()
        });
        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            throw new Error(err.detail || `HTTP ${res.status}`);
        }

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
        showBackupFeedback(`⚠️ Error al descargar "${filename}": ${error.message}`, "error");
    }
};

window.deleteBackup = async function(filename) {
    if (!confirm(`¿Eliminar permanentemente el backup "${filename}"?`)) return;

    try {
        const res = await fetch(`/api/backups/${encodeURIComponent(filename)}`, {
            method: "DELETE",
            headers: getAuthHeaders()
        });
        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            throw new Error(err.detail || `HTTP ${res.status}`);
        }
        showBackupFeedback(`🗑️ Backup "${filename}" eliminado.`, "success");
        await loadBackupsList();
    } catch (error) {
        showBackupFeedback(`⚠️ Error al eliminar "${filename}": ${error.message}`, "error");
    }
};

window.saveMaxBackups = async function() {
    const input = document.getElementById("backup-max-count");
    const btn = document.getElementById("btn-save-max-backups");
    const maxVal = parseInt(input?.value, 10);

    if (isNaN(maxVal) || maxVal < 1 || maxVal > 100) {
        showBackupFeedback("⚠️ El número máximo de backups debe estar entre 1 y 100.", "warning");
        return;
    }

    try {
        if (btn) {
            btn.disabled = true;
            btn.innerText = "Guardando...";
        }

        const res = await fetch("/api/backups/config", {
            method: "PUT",
            headers: getAuthHeaders({ "Content-Type": "application/json", "Accept": "application/json" }),
            body: JSON.stringify({ max_backups: maxVal })
        });

        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            throw new Error(data.detail || `HTTP ${res.status}`);
        }

        const deletedCount = Number(data.deleted_count || 0);
        const extra = deletedCount > 0 ? ` Se han rotado ${deletedCount} backup(s) antiguos.` : "";
        showBackupFeedback(`✅ Límite actualizado a ${maxVal} backup(s).${extra}`, "success");
        await loadBackupsList();
    } catch (error) {
        showBackupFeedback(`⚠️ No se pudo guardar el límite: ${error.message}`, "error");
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.innerText = "Guardar límite";
        }
    }
};

// =========================================================================
// 4. AI PROVIDER (LiteLLM / Ollama) & ADMIN TELEGRAM MODAL (/api/settings/ai)
// =========================================================================

function showAISettingsFeedback(message, type = "info") {
    const box = document.getElementById("ai-settings-feedback");
    if (!box) return;
    const styles = {
        success: "bg-emerald-50 border-emerald-200 text-emerald-900",
        error: "bg-red-50 border-red-200 text-red-800",
        warning: "bg-amber-50 border-amber-200 text-amber-900",
        info: "bg-indigo-50 border-indigo-200 text-indigo-900"
    };
    box.className = `p-3.5 rounded-xl text-xs sm:text-sm border font-medium whitespace-pre-line ${styles[type] || styles.info}`;
    box.textContent = message;
    box.classList.remove("hidden");
}

function hideAISettingsFeedback() {
    document.getElementById("ai-settings-feedback")?.classList.add("hidden");
}

function updateAIProviderSectionsVisibility() {
    const provider = document.getElementById("ai-active-provider")?.value || "litellm";
    const litellmBox = document.getElementById("ai-config-litellm");
    const ollamaBox = document.getElementById("ai-config-ollama");
    if (litellmBox) litellmBox.classList.toggle("hidden", provider !== "litellm");
    if (ollamaBox) ollamaBox.classList.toggle("hidden", provider !== "ollama");
}

function showTelegramSettingsFeedback(message, type = "info") {
    const box = document.getElementById("telegram-settings-feedback");
    if (!box) return;
    const styles = {
        success: "bg-emerald-50 border-emerald-200 text-emerald-900",
        error: "bg-red-50 border-red-200 text-red-800",
        warning: "bg-amber-50 border-amber-200 text-amber-900",
        info: "bg-indigo-50 border-indigo-200 text-indigo-900"
    };
    box.className = `p-3.5 rounded-xl text-xs sm:text-sm border font-medium whitespace-pre-line ${styles[type] || styles.info}`;
    box.textContent = message;
    box.classList.remove("hidden");
}

function hideTelegramSettingsFeedback() {
    document.getElementById("telegram-settings-feedback")?.classList.add("hidden");
}

window.openTelegramSettingsModal = function() {
    hideTelegramSettingsFeedback();
    const box = document.querySelector("#modal-telegram-settings [data-draggable-modal]");
    if (box) {
        box.style.transform = "translate(0px, 0px)";
        box.dataset.dragX = "0";
        box.dataset.dragY = "0";
    }
    document.getElementById("modal-telegram-settings")?.classList.remove("hidden");
    loadAISettings();
};

window.closeTelegramSettingsModal = function() {
    document.getElementById("modal-telegram-settings")?.classList.add("hidden");
};

window.openAISettingsModal = function() {
    hideAISettingsFeedback();
    const box = document.querySelector("#modal-ai-settings [data-draggable-modal]");
    if (box) {
        box.style.transform = "translate(0px, 0px)";
        box.dataset.dragX = "0";
        box.dataset.dragY = "0";
    }
    document.getElementById("modal-ai-settings")?.classList.remove("hidden");
    loadAISettings();
};

window.closeAISettingsModal = function() {
    document.getElementById("modal-ai-settings")?.classList.add("hidden");
};

window.loadAISettings = async function() {
    try {
        const res = await fetch("/api/settings/ai", {
            headers: getAuthHeaders({ "Accept": "application/json" })
        });

        if (res.status === 404) {
            showAISettingsFeedback("Endpoint /api/settings/ai aún no registrado en el backend.", "warning");
            return;
        }

        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            throw new Error(data.detail || `HTTP ${res.status}`);
        }

        const providerSelect = document.getElementById("ai-active-provider");
        const litellmUrl = document.getElementById("ai-litellm-url");
        const litellmModel = document.getElementById("ai-litellm-model");
        const ollamaUrl = document.getElementById("ai-ollama-url");
        const ollamaModel = document.getElementById("ai-ollama-model");
        const telegramToggle = document.getElementById("ai-telegram-enabled");
        const telegramBadge = document.getElementById("ai-telegram-status-badge");
        const providerBadge = document.getElementById("ai-provider-badge");

        if (providerSelect) providerSelect.value = data.active_provider || "litellm";
        if (litellmUrl) litellmUrl.value = data.litellm_base_url || "http://litellm:4000";
        if (litellmModel) litellmModel.value = data.litellm_model || "qwen-gpu";
        if (ollamaUrl) ollamaUrl.value = data.ollama_base_url || "http://ollama:11434";
        if (ollamaModel) ollamaModel.value = data.ollama_model || "llama3.1";
        if (telegramToggle) telegramToggle.checked = Boolean(data.telegram_admin_notifications_enabled);

        if (providerBadge) {
            providerBadge.textContent = (data.active_provider || "litellm").toUpperCase();
        }
        const configured = Boolean(data.telegram_configured);
        if (telegramBadge) {
            telegramBadge.textContent = configured ? "Bot configurado en Vault" : "Sin credenciales en Vault";
            telegramBadge.className = configured
                ? "px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-800"
                : "px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-100 text-amber-800";
        }
        const telegramCardBadge = document.getElementById("telegram-card-badge");
        if (telegramCardBadge) {
            const enabled = Boolean(data.telegram_admin_notifications_enabled);
            telegramCardBadge.textContent = !configured ? "Sin Vault" : (enabled ? "Activo" : "Pausado");
            telegramCardBadge.className = !configured
                ? "px-2 py-0.5 text-xs font-semibold rounded-full bg-amber-100 text-amber-800"
                : (enabled
                    ? "px-2 py-0.5 text-xs font-semibold rounded-full bg-emerald-100 text-emerald-800"
                    : "px-2 py-0.5 text-xs font-semibold rounded-full bg-gray-100 text-gray-700");
        }

        // Populate non-secret SMTP fields only (never display Telegram chat ID)
        const smtpServerInput = document.getElementById("smtp-server");
        const smtpPortInput = document.getElementById("smtp-port");
        if (smtpServerInput && data.smtp_server) smtpServerInput.value = data.smtp_server;
        if (smtpPortInput && data.smtp_port != null) smtpPortInput.value = String(data.smtp_port);

        updateAIProviderSectionsVisibility();
    } catch (error) {
        showAISettingsFeedback(`⚠️ No se pudo cargar la configuración de IA: ${error.message}`, "error");
    }
};

window.saveAISettings = async function(event) {
    if (event) event.preventDefault();

    const btn = document.getElementById("btn-save-ai-settings");
    const payload = {
        active_provider: document.getElementById("ai-active-provider")?.value || "litellm",
        litellm_base_url: (document.getElementById("ai-litellm-url")?.value || "").trim(),
        litellm_model: (document.getElementById("ai-litellm-model")?.value || "").trim(),
        ollama_base_url: (document.getElementById("ai-ollama-url")?.value || "").trim(),
        ollama_model: (document.getElementById("ai-ollama-model")?.value || "").trim(),
        telegram_admin_notifications_enabled: Boolean(document.getElementById("ai-telegram-enabled")?.checked)
    };

    if (!/^https?:\/\//i.test(payload.litellm_base_url) || !/^https?:\/\//i.test(payload.ollama_base_url)) {
        showAISettingsFeedback("⚠️ Las URLs de LiteLLM y Ollama deben comenzar por http:// o https://.", "warning");
        return;
    }
    if (!payload.litellm_model || !payload.ollama_model) {
        showAISettingsFeedback("⚠️ Debes especificar el nombre del modelo para ambos proveedores.", "warning");
        return;
    }

    try {
        if (btn) {
            btn.disabled = true;
            btn.textContent = "Guardando...";
        }

        const res = await fetch("/api/settings/ai", {
            method: "PUT",
            headers: getAuthHeaders({ "Content-Type": "application/json", "Accept": "application/json" }),
            body: JSON.stringify(payload)
        });

        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            throw new Error(data.detail || `HTTP ${res.status}`);
        }

        const providerBadge = document.getElementById("ai-provider-badge");
        if (providerBadge) {
            providerBadge.textContent = (data.active_provider || payload.active_provider).toUpperCase();
        }
        showAISettingsFeedback(
            `✅ Configuración guardada. Proveedor activo: ${(data.active_provider || payload.active_provider).toUpperCase()}.`,
            "success"
        );
    } catch (error) {
        showAISettingsFeedback(`⚠️ No se pudo guardar la configuración: ${error.message}`, "error");
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.textContent = "Guardar Configuración";
        }
    }
};

window.testAIConnection = async function() {
    const btn = document.getElementById("btn-test-ai-connection");
    const provider = document.getElementById("ai-active-provider")?.value || "litellm";
    const baseUrl = provider === "ollama"
        ? (document.getElementById("ai-ollama-url")?.value || "").trim()
        : (document.getElementById("ai-litellm-url")?.value || "").trim();
    const model = provider === "ollama"
        ? (document.getElementById("ai-ollama-model")?.value || "").trim()
        : (document.getElementById("ai-litellm-model")?.value || "").trim();

    try {
        if (btn) {
            btn.disabled = true;
            btn.textContent = "Probando...";
        }
        showAISettingsFeedback(`Comprobando conectividad con ${provider.toUpperCase()} (${baseUrl})...`, "info");

        const res = await fetch("/api/settings/ai/test", {
            method: "POST",
            headers: getAuthHeaders({ "Content-Type": "application/json", "Accept": "application/json" }),
            body: JSON.stringify({ provider, base_url: baseUrl, model })
        });

        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            throw new Error(data.detail || `HTTP ${res.status}`);
        }

        showAISettingsFeedback(`✅ ${data.detail || "Conexión verificada correctamente."}`, "success");
    } catch (error) {
        showAISettingsFeedback(`⚠️ Error de conexión IA: ${error.message}`, "error");
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.textContent = "Probar Conexión IA";
        }
    }
};

window.saveTelegramSettings = async function(event) {
    if (event) event.preventDefault();
    const btn = document.getElementById("btn-save-telegram-settings");
    const payload = {
        active_provider: document.getElementById("ai-active-provider")?.value || "litellm",
        litellm_base_url: (document.getElementById("ai-litellm-url")?.value || "http://litellm:4000").trim(),
        litellm_model: (document.getElementById("ai-litellm-model")?.value || "qwen-gpu").trim(),
        ollama_base_url: (document.getElementById("ai-ollama-url")?.value || "http://ollama:11434").trim(),
        ollama_model: (document.getElementById("ai-ollama-model")?.value || "llama3.1").trim(),
        telegram_admin_notifications_enabled: Boolean(document.getElementById("ai-telegram-enabled")?.checked)
    };

    try {
        if (btn) {
            btn.disabled = true;
            btn.textContent = "Guardando...";
        }
        const res = await fetch("/api/settings/ai", {
            method: "PUT",
            headers: getAuthHeaders({ "Content-Type": "application/json", "Accept": "application/json" }),
            body: JSON.stringify(payload)
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            throw new Error(data.detail || `HTTP ${res.status}`);
        }
        showTelegramSettingsFeedback(
            payload.telegram_admin_notifications_enabled
                ? "✅ Notificaciones Telegram al administrador activadas."
                : "✅ Notificaciones Telegram al administrador pausadas.",
            "success"
        );
        await loadAISettings();
    } catch (error) {
        showTelegramSettingsFeedback(`⚠️ No se pudo guardar la preferencia: ${error.message}`, "error");
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.textContent = "Guardar";
        }
    }
};

window.reloadNotificationsFromVault = async function() {
    const btn = document.getElementById("btn-reload-vault-telegram");
    try {
        if (btn) {
            btn.disabled = true;
            btn.textContent = "Recargando...";
        }
        const res = await fetch("/api/settings/notifications/reload", {
            method: "POST",
            headers: getAuthHeaders({ "Accept": "application/json" })
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            throw new Error(data.detail || `HTTP ${res.status}`);
        }
        await loadAISettings();
        showTelegramSettingsFeedback(
            data.telegram_configured
                ? "✅ Credenciales de Telegram recargadas desde Vault correctamente."
                : "⚠️ Vault recargado, pero faltan TELEGRAM_BOT_TOKEN o TELEGRAM_CHAT_ID en secret/IO_moon/notifications.",
            data.telegram_configured ? "success" : "warning"
        );
    } catch (error) {
        showTelegramSettingsFeedback(`⚠️ No se pudo recargar Vault: ${error.message}`, "error");
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.textContent = "Recargar Vault";
        }
    }
};

window.testAdminTelegramNotification = async function() {
    const btn = document.getElementById("btn-test-telegram");
    try {
        if (btn) {
            btn.disabled = true;
            btn.textContent = "Enviando...";
        }
        const res = await fetch("/api/healthy_system/test_telegram", {
            method: "POST",
            headers: getAuthHeaders({ "Content-Type": "application/json", "Accept": "application/json" }),
            body: JSON.stringify({ message: "Prueba de notificación administrativa desde IO_moon." })
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            throw new Error(data.detail || `HTTP ${res.status}`);
        }
        showTelegramSettingsFeedback("✅ Notificación de prueba enviada al Telegram del administrador.", "success");
    } catch (error) {
        showTelegramSettingsFeedback(`⚠️ No se pudo enviar el aviso de Telegram: ${error.message}`, "error");
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.textContent = "Probar Telegram";
        }
    }
};

// Escape key close and drag support for modals in setting.html
document.addEventListener("DOMContentLoaded", () => {
    const providerSelect = document.getElementById("ai-active-provider");
    if (providerSelect) {
        providerSelect.addEventListener("change", updateAIProviderSectionsVisibility);
    }

    // Load AI & non-secret notification settings on page load
    loadAISettings();

    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape") {
            const tgModal = document.getElementById("modal-telegram-settings");
            if (tgModal && !tgModal.classList.contains("hidden")) {
                closeTelegramSettingsModal();
                return;
            }
            const aiModal = document.getElementById("modal-ai-settings");
            if (aiModal && !aiModal.classList.contains("hidden")) {
                closeAISettingsModal();
                return;
            }
            const modal = document.getElementById("modal-backup-management");
            if (modal && !modal.classList.contains("hidden")) {
                closeBackupsModal();
            }
        }
    });

    document.querySelectorAll("[data-draggable-modal]").forEach(modalBox => {
        const handle = modalBox.querySelector("[data-drag-handle]");
        if (!handle) return;

        let isDragging = false;
        let startX = 0, startY = 0, offsetX = 0, offsetY = 0;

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
});