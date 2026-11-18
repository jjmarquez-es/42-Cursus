# M365 Tenant Audit Dashboard & Report Generator

## Objetivo del Proyecto
Desarrollar una aplicación web completa de solo lectura para auditar un tenant de Microsoft Entra ID / Microsoft 365 mediante la API de Microsoft Graph, mostrar métricas clave en un dashboard interactivo y generar informes descargables (PDF / CSV / JSON).

## Stack Tecnológico
- **Backend:** Python 3.11+, FastAPI, Uvicorn, `httpx` (asíncrono), `python-dotenv`, `pydantic`.
- **Almacenamiento:** SQLite local (`audit_snapshots.db`) para guardar instantáneas históricas de auditorías y permitir modo demostración (*mock*) cuando no haya permisos aprobados.
- **Frontend:** HTML5, Tailwind CSS (vía CDN para desarrollo ágil), Chart.js (gráficas del dashboard) y JavaScript moderno (Vanilla ES6+) servido desde FastAPI (`StaticFiles` / `Jinja2Templates`).
- **Generación de Informes:** Exportación a CSV nativo y generación de informe ejecutivo en PDF (usando `weasyprint` o `reportlab`) o vista imprimible limpia.

## Reglas Estrictas de Seguridad y Autenticación
1. **Credenciales:** Leer siempre `TENANT_ID`, `CLIENT_ID` y `CLIENT_SECRET` desde `.env`. Nunca hardcodear secretos ni imprimir tokens completos en logs.
2. **Solo Lectura:** Utilizar exclusivamente peticiones `GET` contra `https://graph.microsoft.com/v1.0` y `/beta` (solo para estado de MFA si aplica). Nunca realizar operaciones de escritura (`POST`, `PATCH`, `DELETE`) sobre el tenant.
3. **Resiliencia y Modo Fallback (Mock):** Si Microsoft Graph devuelve `403 Forbidden` (por falta de *Admin Consent* en algún scope) o `401 Unauthorized`, el backend debe capturar el error de forma controlada, indicar qué permiso falta y permitir activar un modo de datos simulados realistas (`MOCK_MODE=true`) para probar el dashboard y los informes sin bloqueos.
4. **Paginación y Throttling:** Gestionar siempre `@odata.nextLink` para obtener colecciones completas y respetar cabeceras `Retry-After` ante códigos `429`.

## Estructura de Directorios Objetivo
```text
m365-audit/
├── AGENTS.md
├── .env
├── requirements.txt
├── app/
│   ├── main.py              # Punto de entrada FastAPI y rutas de vistas/API
│   ├── config.py            # Carga y validación de variables de entorno
│   ├── graph_client.py      # Autenticación OAuth2 (Client Credentials) y peticiones GET
│   ├── audit_engine.py      # Lógica de análisis, cálculo de KPIs y modo mock
│   ├── report_generator.py  # Generación de informes PDF y CSV
│   └── static/
│       ├── index.html       # Dashboard principal con gráficas y tablas
│       └── app.js           # Consumo de la API interna y renderizado
