/**
 * IO_moon - Chatbot Controller (AI Text-to-SQL with SSE Streaming)
 * File: js/chat.js
 */

document.addEventListener('DOMContentLoaded', async () => {
    let user = null;
    if (typeof verifyAccess === 'function') {
        user = await verifyAccess(false);
        if (!user) return;
    }

    const userObj = user?.user || user || {};
    const role = String(userObj.role || 'USER').split('.').pop().toUpperCase();

    // Update subtitle and initial prompt based on role scope
    const scopeSubtitle = document.getElementById('chat-scope-subtitle');
    if (scopeSubtitle) {
        scopeSubtitle.textContent = role === 'USER'
            ? 'Consulta tus propios documentos, facturas y albaranes en lenguaje natural.'
            : 'Consulta la base de datos documental en lenguaje natural.';
    }

    const welcomeMsg = document.getElementById('chat-welcome-message');
    if (welcomeMsg && role === 'USER') {
        welcomeMsg.textContent = 'Hola. Soy el asistente de datos de IO_moon. Puedes preguntarme sobre tus documentos, facturas o albaranes registrados.';
    }

    const chatForm = document.getElementById('chat-form');
    const chatInput = document.getElementById('chat-input');
    const chatHistory = document.getElementById('chat-history');
    const btnSend = document.getElementById('btn-send');

    if (!chatForm || !chatInput || !chatHistory) return;

    chatHistory.setAttribute('aria-live', 'polite');

    chatInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            chatForm.requestSubmit();
        }
    });

    chatForm.addEventListener('submit', async (e) => {
        e.preventDefault();

        const query = chatInput.value.trim();
        const token = sessionStorage.getItem('access_token');

        if (!query) return;

        appendMessage('user', query);
        chatInput.value = '';
        showTypingIndicator();
        toggleInput(false);

        try {
            const url = `/api/chat/ask?query=${encodeURIComponent(query)}&stream=true`;
            const headers = {
                'Accept': 'text/event-stream, application/json',
                ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
            };

            const response = await fetch(url, {
                method: 'POST',
                headers: headers,
            });

            removeTypingIndicator();

            if (!response.ok) {
                let detail = 'Fallo en la comunicación con el motor de IA.';
                try {
                    const errData = await response.json();
                    detail = errData.detail || detail;
                } catch { /* non-JSON response */ }

                if (response.status === 429) {
                    appendMessage('bot', `⏳ Límite de peticiones alcanzado (429): ${detail}`);
                } else if (response.status === 401) {
                    appendMessage('bot', `🔒 Sesión expirada (401): ${detail}`);
                    sessionStorage.clear();
                    setTimeout(() => window.location.replace('index.html'), 1800);
                } else if (response.status === 403) {
                    appendMessage('bot', `🔒 Sin permisos para consultar el chat (403): ${detail}`);
                } else if (response.status === 503) {
                    appendMessage('bot', `⚠️ Motor de IA no disponible (503): ${detail}`);
                } else {
                    appendMessage('bot', `❌ Error (${response.status}): ${detail}`);
                }
                return;
            }

            const contentType = response.headers.get('content-type') || '';

            // MODE 1: SSE Streaming (token by token)
            if (contentType.includes('text/event-stream') && response.body) {
                const { textEl, debugContainer } = createStreamingBotBubble();
                const reader = response.body.getReader();
                const decoder = new TextDecoder('utf-8');
                let buffer = '';
                let fullText = '';

                const processEventBlock = (rawEvent) => {
                    const dataLine = rawEvent
                        .split('\n')
                        .find((line) => line.startsWith('data: '));
                    if (!dataLine) return;

                    const payloadStr = dataLine.slice(6).trim();
                    if (!payloadStr || payloadStr === '[DONE]') return;

                    try {
                        const evt = JSON.parse(payloadStr);

                        if (evt.type === 'token' && evt.content) {
                            fullText += evt.content;
                            textEl.textContent = fullText;
                            chatHistory.scrollTop = chatHistory.scrollHeight;
                        } else if (evt.type === 'meta' && evt.debug_sql) {
                            renderDebugSql(debugContainer, evt.debug_sql);
                            chatHistory.scrollTop = chatHistory.scrollHeight;
                        } else if (evt.type === 'error') {
                            fullText += `\n❌ ${evt.detail || 'Error durante la generación.'}`;
                            textEl.textContent = fullText;
                        }
                    } catch {
                        console.warn('Ignored SSE chunk:', payloadStr);
                    }
                };

                while (true) {
                    const { value, done } = await reader.read();
                    if (done) break;

                    buffer += decoder.decode(value, { stream: true });
                    const events = buffer.split(/\r?\n\r?\n/);
                    buffer = events.pop() || '';
                    events.forEach(processEventBlock);
                }

                if (buffer.trim()) {
                    processEventBlock(buffer);
                }
            } else {
                // MODE 2: Standard JSON response (warnings or stream=false)
                const data = await response.json();
                appendMessage('bot', data.answer || 'Sin respuesta del motor de IA.', data.debug_sql);
            }
        } catch {
            removeTypingIndicator();
            appendMessage('bot', '🔌 Error de conexión: No se pudo contactar con el backend FastAPI.');
        } finally {
            toggleInput(true);
            chatInput.focus();
        }
    });

    function createStreamingBotBubble() {
        const msgDiv = document.createElement('div');
        msgDiv.className = 'flex justify-start';

        const bubble = document.createElement('div');
        bubble.className = 'bg-white border border-gray-200 text-gray-800 rounded-2xl rounded-tl-sm px-4 py-3 max-w-[85%] sm:max-w-[80%] shadow-sm text-sm';

        const textEl = document.createElement('p');
        textEl.className = 'leading-relaxed whitespace-pre-wrap bot-stream-text';

        const debugContainer = document.createElement('div');
        debugContainer.className = 'bot-debug-container';

        bubble.appendChild(textEl);
        bubble.appendChild(debugContainer);
        msgDiv.appendChild(bubble);

        chatHistory.appendChild(msgDiv);
        chatHistory.scrollTop = chatHistory.scrollHeight;

        return { textEl, debugContainer };
    }

    function renderDebugSql(container, debugSql) {
        container.textContent = '';

        const wrapper = document.createElement('div');
        wrapper.className = 'mt-3 pt-2.5 border-t border-gray-100';

        const header = document.createElement('div');
        header.className = 'flex items-center justify-between mb-1.5';

        const title = document.createElement('span');
        title.className = 'text-[10px] font-bold text-gray-400 uppercase tracking-wider';
        title.textContent = 'SQL Ejecutado';

        header.appendChild(title);

        if (window.UI && typeof window.UI.Badge === 'function') {
            header.appendChild(window.UI.Badge('PostgreSQL · READ ONLY', 'success'));
        } else {
            const badge = document.createElement('span');
            badge.className = 'text-[10px] text-emerald-600 font-mono';
            badge.textContent = 'PostgreSQL';
            header.appendChild(badge);
        }

        const pre = document.createElement('pre');
        pre.className = 'bg-slate-900 text-emerald-400 p-2.5 rounded-lg text-xs font-mono overflow-x-auto';

        const code = document.createElement('code');
        code.textContent = debugSql;

        pre.appendChild(code);
        wrapper.appendChild(header);
        wrapper.appendChild(pre);
        container.appendChild(wrapper);
    }

    function appendMessage(role, text, debugSql = null) {
        const msgDiv = document.createElement('div');
        msgDiv.className = `flex ${role === 'user' ? 'justify-end' : 'justify-start'}`;

        const bubble = document.createElement('div');
        const p = document.createElement('p');
        p.textContent = text;

        if (role === 'user') {
            bubble.className = 'bg-indigo-600 text-white rounded-2xl rounded-tr-sm px-4 py-3 max-w-[85%] sm:max-w-[75%] shadow-sm text-sm';
            p.className = 'whitespace-pre-wrap';
            bubble.appendChild(p);
        } else {
            bubble.className = 'bg-white border border-gray-200 text-gray-800 rounded-2xl rounded-tl-sm px-4 py-3 max-w-[85%] sm:max-w-[80%] shadow-sm text-sm';
            p.className = 'leading-relaxed whitespace-pre-wrap';
            bubble.appendChild(p);

            if (debugSql) {
                const debugContainer = document.createElement('div');
                renderDebugSql(debugContainer, debugSql);
                bubble.appendChild(debugContainer);
            }
        }

        msgDiv.appendChild(bubble);
        chatHistory.appendChild(msgDiv);
        chatHistory.scrollTop = chatHistory.scrollHeight;
    }

    function showTypingIndicator() {
        const template = document.getElementById('typing-indicator');
        if (!template) return;
        const clone = template.content.cloneNode(true);
        chatHistory.appendChild(clone);
        chatHistory.scrollTop = chatHistory.scrollHeight;
    }

    function removeTypingIndicator() {
        const typingElem = document.getElementById('temp-typing');
        if (typingElem) typingElem.remove();
    }

    function toggleInput(enabled) {
        chatInput.disabled = !enabled;
        if (!btnSend) return;
        btnSend.disabled = !enabled;

        const labelSpan = btnSend.querySelector('span') || btnSend;
        if (enabled) {
            labelSpan.textContent = 'Enviar';
            btnSend.classList.remove('opacity-60', 'cursor-not-allowed');
        } else {
            labelSpan.textContent = '...';
            btnSend.classList.add('opacity-60', 'cursor-not-allowed');
        }
    }
});