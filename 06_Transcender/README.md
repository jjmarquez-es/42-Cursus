*This project has been created as part of the 42 curriculum by jumarque, juagomez, emcorona and alexigar.*

# io_moon (ft_transcendence)

**Contents**

- [A. Description](#a-description)
- [B. Instructions](#b-instructions)
- [C. Resources](#c-resources)
- [D.1 Team Information](#d1-team-information)
- [D.2 Project Management](#d2-project-management)
- [D.3 Technical Stack](#d3-technical-stack)
- [D.4 Database Schema](#d4-database-schema)
- [D.5 Features List](#d5-features-list)
- [D.6 Modules](#d6-modules)
- [D.7 Individual Contributions](#d7-individual-contributions)

# A. Description

**io_moon** is a web application for managing invoices, delivery notes and their original documents. It turns uploaded files into structured, searchable records through text extraction, OCR and an AI model, with a manual review step before saving business data.

The goal is to bring document intake, consultation and data exchange into one interface while controlling who can access and modify each resource.

## A.1 Key features

- **Document management:** individual and batch intake, drag and drop, camera input, authenticated preview, download and deletion.
- **AI-assisted extraction:** text/OCR processing, invoice and delivery-note classification, structured field extraction and manual correction before saving.
- **Search and business records:** filters, sorting and pagination for documents, invoices and delivery notes, with linked companies and invoice lines.
- **Data exchange:** CSV/JSON/XML imports and filtered JSON/CSV/XLSX/ZIP exports, including export previews.
- **Account security:** invitation registration, password authentication, JWT sessions, email-based 2FA and Google OAuth.
- **Role-based access:** ADMIN, DOCUMENT_MANAGER, DOCUMENT_READER and USER permissions enforced by the backend.
- **Document assistant:** natural-language questions mapped to an authorized query catalogue, with streamed AI answers.
- **Notifications and privacy:** email/Telegram notifications, personal-data export and confirmed account deletion.
- **Operations:** HTTPS, health checks, system status, scheduled and on-demand backups (`/api/backups`), hot-reloadable Vault notifications (`/api/settings/notifications/reload`), runtime AI provider switching (`LiteLLM` / local `Ollama` via `/api/settings/ai`) and recovery tooling.

## A.2 Document and structured-data workflows

```mermaid
flowchart TB
    User["Authenticated user"]
    Access["API access checks<br/>Identity · Role · Ownership where applicable"]
    User --> Access

    subgraph Originals["Original-document workflow"]
        Upload["Original-file upload"]
        Validate["Size and MIME validation<br/>Declared type + Actual content"]
        Scan{"ClamAV scan"}
        Reject["Reject upload<br/>Quarantine detected threats"]
        Dedup{"SHA-256 duplicate check"}
        Existing["Return existing document for its owner"]
        Conflict["Reject conflicting ownership"]
        Store["Fernet encryption<br/>Original storage + Document registration"]
        Extract["On-demand extraction<br/>Access check · Document lock"]
        Temporary["Decrypt into temporary storage"]
        Readers["Format readers<br/>Native PDF: PyMuPDF<br/>TXT / RTF: Python open()<br/>Spreadsheets: pandas.read_excel()<br/>DOCX: python-docx"]
        OCR["PaddleOCR<br/>Images / Sparse-text PDF fallback"]
        Text["Extracted text"]
        AI["LiteLLM or Ollama → Inference"]
        Parse["Structured response validation<br/>Complete JSON · Finite numeric values"]
        Review["User review and correction"]

        Upload --> Validate --> Scan
        Scan -->|Threat or scanner failure| Reject
        Scan -->|Clean| Dedup
        Dedup -->|Same owner| Existing
        Dedup -->|Different owner| Conflict
        Dedup -->|New content| Store
        Store --> Extract
        Existing -. "Existing document remains accessible to its owner" .-> Extract
        Extract --> Temporary
        Temporary --> Readers --> Text
        Temporary --> OCR --> Text
        Text --> AI --> Parse --> Review
    end

    subgraph Imports["Structured-import workflow"]
        Import["CSV / JSON / XML"]
        Schema["Schema and batch validation"]
        Transaction["Batch transaction<br/>Resolve/create companies by CIF · Insert records"]
        Import --> Schema --> Transaction
    end

    Save["Persist business records<br/>Invoices · Invoice lines · Delivery notes"]
    Records[("PostgreSQL")]
    Notify["Post-commit notifications<br/>Where implemented"]

    Access --> Upload
    Access --> Import
    Review --> Save
    Transaction --> Save
    Save --> Records
    Save -.-> Notify
```

Extraction and saving are separate user actions. Temporary extraction files are cleaned up after processing. Structured CSV/JSON/XML imports create business records without automatically storing an original document or passing through its antivirus/extraction pipeline.

**Encryption scope:** one installation-wide `APP_ENCRYPTION_KEY` protects file contents and selected text fields. Access isolation comes from authorization and ownership checks. Vault loads secrets into backend memory; private bootstrap configuration is also supplied through `src/.env`.

**AI scope:** OCR runs in the application environment. Extracted text and authorized chat context can be sent to the configured remote inference service through LiteLLM or Ollama local. The active provider (`litellm` or `ollama`) can be switched at runtime via `/api/settings/ai` without restart.

# B. Instructions

## B.1 Step-by-step instructions to run the project:

### B.1.0 Prerequisites

- Linux, or a Docker-capable macOS/WSL2 environment with Bash/POSIX shell and Unix utilities.
- Docker Engine/Desktop with the **Docker Compose v2** plugin (`docker compose`).
- Git, GNU Make and OpenSSL. Host Python 3 is needed for the test helper.
- Ports **443** (application) and **4000** (configured LiteLLM proxy route if using remote inference) available.
- Network access for image/dependency downloads, ClamAV signatures, OCR resources and remote inference; valid remote AI credentials when using LiteLLM.

Python 3.11/PostgreSQL 16 run in containers. Host Node.js is optional: Tailwind uses an available executable or a Node 20 container running Tailwind 3.4.17. The configured AI alias is `qwen-gpu`; see [LiteLLM configuration](https://github.com/jjmarquez-es/Transcender/blob/main/src/deployment/litellm/config.yaml) when using remote inference, or direct Ollama connection for local models.

### B.1.1. Get the project and configure it

```bash
git clone https://github.com/jjmarquez-es/Transcender.git
cd Transcender/src
cp .env.example .env
```

For an existing checkout, enter its `src` directory. Edit `.env` before starting and keep it outside version control.

| Configuration | Setup |
| --- | --- |
| Vault | Set a private `VAULT_TOKEN`. Compose uses Vault development mode. |
| Encryption | Set `APP_ENCRYPTION_KEY` to a Fernet-compatible key: URL-safe Base64 encoding of 32 random bytes. Preserve it for the installation and its backups. |
| Database | Set `DB_PASSWORD`; retain or deliberately adjust the host/name/user defaults. |
| Authentication | Set independent `JWT_SECRET_KEY`, `TWO_FACTOR_SECRET_KEY` and `OAUTH_SESSION_SECRET` values. |
| Administrator | Set `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD` and `BOOTSTRAP_ADMIN_FULL_NAME`. Password: 8–128 characters, including at least one uppercase ASCII letter (A–Z), one lowercase ASCII letter (a–z), one digit (0–9) and one ASCII punctuation symbol. See the [password policy](https://github.com/jjmarquez-es/Transcender/blob/main/docs/api.md#password-policy). |
| Public API | Set `PUBLIC_API_KEY`. Defaults: 60 requests per 60 seconds for the shared public quota. |
| LiteLLM / Ollama | Keep `ACTIVE_PROVIDER=litellm` or switch to `ollama` at runtime via `/api/settings/ai`; configure `LITELLM_API_KEY` (starting with `sk-`), `LITELLM_SALT_KEY`, `REMOTE_LITELLM_API_BASE` and `REMOTE_LITELLM_API_KEY` for remote inference, or `OLLAMA_BASE_URL` and `OLLAMA_MODEL` for local Ollama. |
| Frontend | Set `FRONTEND_ORIGIN` to the browser's HTTPS origin; default: `https://localhost`. |
| Google OAuth | Set the four `GOOGLE_*` fields and register matching provider callbacks when enabling Google authentication. See below. |
| Notifications | Mailpit defaults support local email. Telegram requires `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in Vault (`secret/IO_moon/notifications`, never exposed to the browser). Admin alerts can be toggled and reloaded from Vault in Settings. |
| Backups | Scheduled daily backups at 03:00 (`Europe/Madrid`) plus on-demand creation, download, deletion and configurable retention (`1..100`, shared via `/backups/.backup_config.json`) through `/api/backups`. |

Generate a fresh random value for each independent secret field, for example:

```bash
openssl rand -hex 32
```

Generate a Fernet-compatible application key:

```bash
openssl rand -base64 32 | tr '+/' '-_'
```

Use the generated values in private configuration. Preserve `APP_ENCRYPTION_KEY` and `LITELLM_SALT_KEY` across restarts/recovery. The initializer rejects a different application key when one is already stored in Vault. Quote values containing spaces or shell-special characters: startup scripts source `.env` as shell configuration.

For Google OAuth, register `https://localhost/api/auth/google/callback` and `https://localhost/api/auth/google/link/callback`, adjusted to your origin. Vault loads the OAuth block during startup; keep all four Google fields empty for local authentication only, or provide the complete set to enable Google. Link Google to an existing local account from Profile before using Google sign-in. Login/link results return to the originating page through a popup.

### B.1.2. Build and start

From `src/`:

```bash
make
```

This generates local TLS certificates, compiles Tailwind, builds containers, starts PostgreSQL/Vault, provisions secrets and starts the services. Normal startup includes Vault initialization automatically and does not insert sample accounts or business records. The backend creates the configured bootstrap administrator only when no administrator exists.

**Optional sample data:** after startup, run `ALLOW_DEV_SEED=true make seed` from `src/` only in development/demo environments when you want sample accounts and business records. `seed_datas.sh` is guarded by `ALLOW_DEV_SEED=true` and requires explicit passwords (no hardcoded defaults). Routine `make` startup does not invoke it.

### B.1.3. Check startup and open the application

```bash
docker compose ps
curl --cacert deployment/certs/IO_moon.crt \
  https://localhost/api/healthy_system/live
```

Liveness returns `{"status":"alive"}`. Dependency readiness is a separate authenticated endpoint.

| Service | Address |
| --- | --- |
| Application | [https://localhost/](https://localhost/) |
| Swagger UI | [https://localhost/api/docs](https://localhost/api/docs) or [https://localhost/docs](https://localhost/docs) |
| ReDoc | [https://localhost/redoc](https://localhost/redoc) |
| Email inbox | [https://localhost/mail/](https://localhost/mail/) |
| Database administration | [https://localhost/db_admin/](https://localhost/db_admin/) |
| Vault UI | [https://localhost/ui/](https://localhost/ui/) |

The generated certificate is self-signed for `localhost`. Configure local browser trust for it and use the matching host name. Database administration uses server `db` and the installation's configured credentials.

ReDoc uses a pinned 2.5.1 JavaScript bundle from jsDelivr. The browser needs access to that CDN to render `/redoc`; the API schema remains available separately at `/openapi.json`. See [API documentation](https://github.com/jjmarquez-es/Transcender/blob/main/docs/api.md#interactive-documentation) for the documentation routes and [Operations](https://github.com/jjmarquez-es/Transcender/blob/main/docs/operations.md#interactive-documentation) if the page is blank.

### B.1.4. Use the application

1. Sign in as an administrator, invite users and assign appropriate roles.
2. Select individual documents or a batch in the dashboard. Structured invoice/delivery-note CSV/JSON/XML files use import; originals use upload/extraction.
3. Review extracted values and company details before saving.
4. Search records, preview/download originals or export filtered data.
5. Ask the document assistant questions within the account's authorized scope.
6. Use profile, user administration and system settings for the corresponding tasks.

Default limits: **5 MiB** per original upload; **10 MiB** and **10,000 records** per structured import. Nginx allows 11 MiB requests specifically for import multipart overhead. Server configuration is authoritative when client-side limits differ.

## B.2 Public API

External clients supply both `X-API-Key` and `Authorization: Bearer <access_token>`. User role restrictions still apply.

| Method | Invoice route | Delivery-note route |
| --- | --- | --- |
| GET | `/api/public/invoices` | `/api/public/notes` |
| GET | `/api/public/invoices/{invoice_id}` | `/api/public/notes/{delivery_id}` |
| POST | `/api/public/invoices` | `/api/public/notes` |
| PUT | `/api/public/invoices/{invoice_id}` | `/api/public/notes/{delivery_id}` |
| DELETE | `/api/public/invoices/{invoice_id}` | `/api/public/notes/{delivery_id}` |

Exhausting the shared process-local quota returns `429` and `Retry-After`. Swagger documents authentication and request/response schemas. The frontend uses regular authenticated application routes.

## B.3 Maintenance and recovery

Run maintenance commands from `src/`.

| Command | Effect |
| --- | --- |
| `make` / `make up` | Build and start services with Vault provisioning; no sample-data seed. |
| `make seed` | Explicitly insert/update sample accounts and business data after startup. |
| `make stop` / `make start` | Pause/resume existing containers without re-running provisioning. |
| `make down` | Remove containers/networks while preserving named volumes and host storage. |
| `make logs` | Follow service logs. |
| `docker compose ps` | Show container/health status. |
| `make clean` | Remove containers and named volumes, including PostgreSQL data. |
| `make fclean` | Also remove service images, certificates, generated CSS, document storage and backups. |
| `make re` | Destructive full cleanup followed by a fresh build/start. |

Vault development mode has no persistent storage volume. Recreating Vault clears its secrets; provision the same private configuration before the backend can use them again.

The backup container creates daily archives at 03:00 in its configured timezone, combining a PostgreSQL SQL dump and `/storage`. Archives are saved in the repository's `backups/` directory, with a default retention target of three archives. Protect the original encryption key separately: the archive does not contain a Vault backup or private `.env` configuration.

The recovery entry point is `src/deployment/scripts/restore.sh`. It first requires a readable `src/.env` and an `APP_ENCRYPTION_KEY` with the expected format; this does not prove that the key matches the archived documents. It asks for the literal confirmation `RESTORE`, validates the archive, stops the backend, replaces stored documents, recreates/imports the application database and restarts the backend. Use an isolated recovery environment with the original encryption key, then verify document decryption and a known original's SHA-256. See [Operations](https://github.com/jjmarquez-es/Transcender/blob/main/docs/operations.md#recovery-environment).

## B.4 Testing

Run automated checks from the repository root against a configured environment:

```bash
python3 src/backend/tests/run_checks.py smoke \
  --ca src/deployment/certs/IO_moon.crt

python3 src/backend/tests/run_checks.py regression

python3 src/backend/tests/run_checks.py prepare
```

The launcher requires one of three modes: `smoke` makes anonymous HTTPS GET checks; `regression` runs automated test suites; `prepare` generates synthetic samples without accessing Docker or the database. Within `regression`, the five suites are `antivirus`, `import`, `upload`, `view` and `delete`, all selected by default with their documented isolation and dependencies. Use `regression --suites upload` to run only upload tests. Reports and samples are written to a new temporary directory.

The [testing guide](https://github.com/jjmarquez-es/Transcender/blob/main/docs/testing/README.md) explains setup, sample preparation and scope. Use [manual checks](https://github.com/jjmarquez-es/Transcender/blob/main/docs/testing/manual-checks.md) and [application workflows](https://github.com/jjmarquez-es/Transcender/blob/main/docs/testing/workflows.md) for browser, provider, multiuser and recovery behavior. A successful isolated suite does not establish a complete service integration result.

### Deployment notes

- The supplied environment uses self-signed TLS, Vault development mode, optional sample seeding and administrative support interfaces.
- Upload acceptance and extraction support differ. Structured imports require the documented invoice/delivery-note schema; arbitrary CSV/JSON/XML files are not AI extraction inputs. See [import examples](https://github.com/jjmarquez-es/Transcender/blob/main/docs/examples/imports/README.md).
- Sparse-text PDF fallback performs OCR on the first page. Extracted fields require human review.
- Recovery requires the original installation encryption key and corresponding data; follow [operations](https://github.com/jjmarquez-es/Transcender/blob/main/docs/operations.md).
- Public API quotas are held in memory per process; scaling requires shared quota storage.
- Account deletion can preserve business documents, backups and previously delivered messages according to the [privacy policy](https://github.com/jjmarquez-es/Transcender/blob/main/docs/privacy.md).

# C. Resources

### C.1 Project documentation

- [Source repository and commit history](https://github.com/jjmarquez-es/Transcender).
- [Documentation index](https://github.com/jjmarquez-es/Transcender/blob/main/docs/README.md) and [architecture](https://github.com/jjmarquez-es/Transcender/blob/main/docs/architecture.md).
- [API reference](https://github.com/jjmarquez-es/Transcender/blob/main/docs/api.md) and [application permissions](https://github.com/jjmarquez-es/Transcender/blob/main/docs/permissions.md).
- [Configuration](https://github.com/jjmarquez-es/Transcender/blob/main/docs/configuration.md) and [operations](https://github.com/jjmarquez-es/Transcender/blob/main/docs/operations.md).
- [Design system](https://github.com/jjmarquez-es/Transcender/blob/main/docs/design-system.md) and [contributing](https://github.com/jjmarquez-es/Transcender/blob/main/docs/contributing.md).
- [Testing](https://github.com/jjmarquez-es/Transcender/blob/main/docs/testing/README.md) and [examples](https://github.com/jjmarquez-es/Transcender/blob/main/docs/examples/README.md).
- [Privacy policy](https://github.com/jjmarquez-es/Transcender/blob/main/docs/privacy.md), [public privacy page](https://github.com/jjmarquez-es/Transcender/blob/main/src/frontend/privacy.html) and [Terms of Service in Spanish](https://github.com/jjmarquez-es/Transcender/blob/main/src/frontend/terms.html).

### C.2 Technical documentation

- [FastAPI](https://fastapi.tiangolo.com/) and [Pydantic](https://docs.pydantic.dev/).
- [SQLModel](https://sqlmodel.tiangolo.com/) and [PostgreSQL](https://www.postgresql.org/docs/16/).
- [Docker Compose](https://docs.docker.com/compose/) and [Nginx](https://nginx.org/en/docs/).
- [HashiCorp Vault](https://developer.hashicorp.com/vault/docs) and [Fernet](https://cryptography.io/en/latest/fernet/).
- [ClamAV](https://docs.clamav.net/), [PyMuPDF](https://pymupdf.readthedocs.io/) and [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR).
- [LiteLLM](https://docs.litellm.ai/), [Authlib](https://docs.authlib.org/) and [Google OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect).
- [Tailwind CSS v3](https://v3.tailwindcss.com/docs) and [MDN Web Docs](https://developer.mozilla.org/en-US/docs/Web).

### C.3 AI usage during development

AI assistance was used for code review/debugging, discussing implementation alternatives, preparing regression tests and revising technical documentation.

> Team members reviewed and adapted AI-generated suggestions before integration. Test scope and results are documented separately.

Development assistance is separate from io_moon's runtime AI features: extraction/classification and natural-language catalogue answers use the configured model through LiteLLM or Ollama. Team members remain responsible for reviewing contributions, understanding the implementation and recording what was actually tested.

# D. Additional sections required

## D.1 Team Information

| Login | Assigned roles | Responsibilities |
| --- | --- | --- |
| **juagomez** | Product Owner (PO), Developer | Defines product scope, maintains priorities and validates delivered functionality. Develops the core backend, database access, authentication, permissions, public API and notifications. |
| **emcorona** | Project Manager (PM), Developer | Coordinates planning, tracks progress and blockers, maintains the roadmap and technical documentation. Develops import/export and document management, and prepares regression and integration checks. |
| **jumarque** | Technical Lead / Architect, Developer | Coordinates architecture, technology choices and technical reviews. Develops the frontend, design system, container infrastructure, Vault integration, document security and AI/OCR integration. |
| **alexigar** | Developer | Develops operational tooling: health checks, scheduled database/document backups, retention and disaster recovery. |

All four members implement, review, test and document their assigned work. Management roles complement development responsibilities.

## D.2 Project Management

- **Planning:** a shared Google Sheets roadmap records mandatory requirements, modules, priorities, frontend/backend owners, implementation evidence and validation tasks.
- **Task distribution:** work is divided by functional area, with frontend/backend integration assigned explicitly.
- **Communication:** WhatsApp supports day-to-day coordination. Meetings take place through Google Meet and in person at Campus 42.
- **Version control:** GitHub hosts the repository and pull requests. Feature, fix and refactoring branches are integrated into `develop`; `main` is reserved for delivery-ready code. The team uses Conventional Commits and teammate reviews for important changes.
- **Validation:** automated suites and manual scenarios are recorded separately from implementation status. Completed development can still have pending acceptance checks.

See the [contribution workflow](https://github.com/jjmarquez-es/Transcender/blob/main/docs/contributing.md) and [testing guide](https://github.com/jjmarquez-es/Transcender/blob/main/docs/testing/README.md).

## D.3 Technical Stack

| Layer | Technologies | Purpose and rationale |
| --- | --- | --- |
| Frontend | HTML5, Vanilla JavaScript, Tailwind CSS 3.4, custom CSS and reusable UI components | Browser-native interaction with shared styles/components, served directly by Nginx. Tailwind is compiled during startup. |
| Backend | Python 3.11, FastAPI 0.110, Uvicorn, Pydantic 2.6 | Typed contracts, dependency-based authorization, asynchronous provider calls and generated OpenAPI documentation. |
| Database | PostgreSQL 16 | Transactions, foreign keys, unique constraints and precise decimal types for business records. |
| ORM | SQLModel 0.0.16 / SQLAlchemy | Typed models, repositories, relationships and explicit transaction boundaries alongside SQL-defined constraints. |
| Authentication | pwdlib/Argon2, PyJWT, Authlib | Password hashing, signed access tokens and OAuth. Email challenges support invitation registration and 2FA. |
| Secrets and encryption | HashiCorp Vault 1.15, cryptography/Fernet | Centralized application secrets and authenticated encryption of original files and selected text fields. |
| File security | libmagic, ClamAV, SHA-256 | Content-type inspection, malware scanning/quarantine and content deduplication. |
| Text extraction/OCR | PyMuPDF, PaddleOCR/PaddlePaddle, Pillow, pandas, python-docx | Native PDF text extraction, OCR fallback, image preprocessing and document-format readers. |
| AI | LiteLLM, HTTPX, remote `qwen-gpu` model alias or direct Ollama | A common model API with separate clients for extraction and streamed chat answers. Supports dynamic switching between LiteLLM (remote) and Ollama (local) at runtime. |
| Data exchange | CSV/JSON parsers, defusedxml, openpyxl, ZIP | Structured imports, defensive XML parsing, spreadsheets and export bundles. |
| Notifications | SMTP/Mailpit, Telegram Bot API | Local email inspection and optional Telegram delivery. Admin notifications configurable via `/api/settings/ai`. |
| Infrastructure | Docker Compose, Nginx, Make, cron, pg_dump | Service orchestration, HTTPS, health checks and scheduled backups. |

Exact Python dependencies are listed in [requirements.txt](https://github.com/jjmarquez-es/Transcender/blob/main/src/backend/requirements.txt); images and mounts are defined in [docker-compose.yml](https://github.com/jjmarquez-es/Transcender/blob/main/src/docker-compose.yml).

### Architecture and processing

The backend is a modular FastAPI application. Docker Compose orchestrates the application and its supporting services on a shared network.

#### Services and infrastructure

```mermaid
flowchart TB
    Browser["Browser<br/>HTML · Vanilla JavaScript · Tailwind CSS"]

    subgraph Deployment["Docker Compose · io_moon"]
        Nginx["Nginx<br/>HTTPS termination · Static frontend · Reverse proxy"]

        subgraph Backend["FastAPI · One modular application"]
            API["API routes<br/>Authentication · Authorization · Validation"]
            Services["Application services<br/>Documents · Business records · Chat · Administration"]
            Repository["Repositories<br/>SQLModel / SQLAlchemy · Transactions"]
            API --> Services --> Repository
        end

        DB[("PostgreSQL 16<br/>Application database + litellm_db")]
        Vault["HashiCorp Vault<br/>Credentials · Installation encryption key"]
        ClamAV["ClamAV<br/>Original-file scanning"]
        LiteLLM["LiteLLM<br/>Document extraction and chat (remote)"]
        Ollama["Ollama<br/>Document extraction and chat (local)"]
        Mailpit["Mailpit<br/>Demonstration email delivery"]
        Adminer["Adminer<br/>Database administration"]
        Backup["Scheduled backup service<br/>Database dump + Document archive"]
        Storage[("doc_storage/<br/>Encrypted originals · Quarantine · Temporary files")]
        Archives[("backups/<br/>Database and document archives")]

        Nginx --> API
        Repository --> DB
        Vault -. "Secrets loaded at startup" .-> Services
        Services --> ClamAV
        Services --> LiteLLM
        Services --> Ollama
        Services --> Storage
        Services --> Mailpit
        Adminer --> DB
        DB --> Backup
        Storage --> Backup
        Backup --> Archives
    end

    Google["Google OAuth<br/>Optional account linking and sign-in"]
    Model["Remote inference service<br/>Configured qwen-gpu model"]
    Telegram["Telegram API<br/>Optional notifications"]

    Browser <-->|HTTPS| Nginx
    Browser <-->|Authorization flow| Google
    API <-->|OAuth callbacks and token exchange| Google
    LiteLLM <-->|Extracted text / Authorized chat context| Model
    Services -->|Local OpenAI-compatible API| Ollama
    Services --> Telegram
```

The FastAPI blocks are layers within one backend container. Nginx also proxies the administrative interfaces for Vault, Mailpit and Adminer. Arrows show logical interactions and data flows; Docker Compose defines service startup dependencies separately. PostgreSQL uses a named volume, while document storage and backup archives use host-mounted directories.

See [Architecture](https://github.com/jjmarquez-es/Transcender/blob/main/docs/architecture.md) for startup, deletion and recovery behavior, and [Operations](https://github.com/jjmarquez-es/Transcender/blob/main/docs/operations.md) for service commands and backup/restore procedures.

## D.4 Database Schema

The schema is defined in [init_schema.sql](https://github.com/jjmarquez-es/Transcender/blob/main/src/deployment/db/init_schema.sql), with ORM mappings in [db_models.py](https://github.com/jjmarquez-es/Transcender/blob/main/src/backend/repository/db_models.py). LiteLLM uses a separate `litellm_db` database.

```mermaid
erDiagram
    users ||--o{ documents : owns
    users ||--o{ authentication_challenges : receives
    documents o|--o| invoices : source
    documents o|--o| delivery_notes : source
    companies ||--o{ invoices : emits
    companies ||--o{ invoices : receives
    companies ||--o{ delivery_notes : supplies
    companies ||--o{ delivery_notes : receives
    invoices ||--o{ invoice_lines : contains
```

| Table | Key fields and types | Relationships and constraints |
| --- | --- | --- |
| `users` | `user_id UUID`, email/password hash `VARCHAR(255)`, `role user_role`, active/2FA `BOOLEAN`, `google_sub VARCHAR(255)` | Unique email and Google identifier. Four application roles. |
| `registration_invitations` | `invitation_id UUID`, `email VARCHAR(255)`, `code_hash VARCHAR(64)`, expiry/consumption `TIMESTAMPTZ`, `attempts INTEGER` | Unique invited email; expiry, attempt and consumption controls. Matched by email rather than a user FK. |
| `authentication_challenges` | `challenge_id UUID`, `user_id UUID`, `code_hash VARCHAR(64)`, `purpose challenge_purpose`, timestamps/attempts | User FK with `ON DELETE CASCADE`. Purposes: login, enable/disable 2FA, account deletion. |
| `documents` | `document_id UUID`, nullable `owner_id UUID`, filename/path, MIME, `size_bytes BIGINT`, `hash_sha256 CHAR(64)`, type/status enums | Unique content hash; owner deletion sets owner to NULL. Statuses: PENDING, IN_PROGRESS, EXTRACTED, ERROR, COMPLETED. |
| `document_deletions` | `document_id UUID`, `storage_path TEXT`, `attempts INTEGER`, `notification_email VARCHAR(255)` | Persistent cleanup queue; attempts constrained to 0–5. No FK to the deleted document row. |
| `companies` | `company_id UUID`, `business_name VARCHAR(255)`, `cif VARCHAR(20)`, `type company_type` | Unique CIF; SUPPLIER, SUBCONTRACTOR, CLIENT or OWN. Business names are encrypted by application services. |
| `invoices` | `invoice_id UUID`, nullable unique `document_id UUID`, emitter/receiver UUIDs, invoice number, `DATE` fields, amounts `DECIMAL(12,2)`, VAT percentage `DECIMAL(5,2)`, references `VARCHAR(100)[]` | Company FKs; unique emitter/number. Source-document deletion cascades to its invoice. Financial validation constraints. |
| `invoice_lines` | `line_id UUID`, `invoice_id UUID`, `line_number INTEGER`, description, `quantity DECIMAL(12,4)`, amounts `DECIMAL(12,2)` | Invoice FK with `ON DELETE CASCADE`; unique position per invoice. |
| `delivery_notes` | `delivery_id UUID`, nullable unique `document_id UUID`, supplier/receiver UUIDs, reference, date and financial fields | Company FKs; unique supplier/reference. Source-document deletion cascades to its delivery note. |

Invoices and delivery notes can also be created through CRUD/import without an original file. Deleting a business record preserves its source document; deleting the source document removes associated business records and invoice lines. Companies are preserved.

## D.5 Features List

Contributors cover the main implementation areas and frontend/backend integration.

| Feature | Functionality | Main contributors |
| --- | --- | --- |
| Registration and authentication | Invitations, code-based registration, password login, JWT sessions and password changes | juagomez; jumarque (UI) |
| Two-factor authentication | Email OTP login and activation/deactivation with expiry, attempts, resend and single-use controls | juagomez; jumarque (UI) |
| Google OAuth | Remote login and linking/unlinking integrated with local accounts and 2FA | juagomez; jumarque (UI) |
| User/role administration | User consultation, invitation/creation, editing, role/state changes and deletion with last-administrator protection | juagomez; jumarque (UI) |
| Document intake | Individual/batch selection, drag and drop, camera input, format routing and processing feedback | jumarque; emcorona (backend) |
| Secure storage | MIME/size checks, ClamAV, quarantine, deduplication and encrypted originals | jumarque; emcorona (management/regression work) |
| Preview/download | Authenticated original retrieval, response headers and ownership checks | emcorona; jumarque (UI) |
| Document deletion | Associated-record deletion and persistent physical cleanup with bounded retries | emcorona; jumarque (UI) |
| Extraction and review | Text/OCR routing, classification, strict AI JSON handling and correction before save | jumarque; juagomez (backend refinement) |
| Invoice/delivery-note CRUD | Search, creation, complete updates and deletion, including invoice lines/company references | juagomez; jumarque (UI) |
| Advanced search | Combined filters, sorting, pagination and authorized document scope | juagomez; jumarque (UI) |
| Structured imports | CSV/JSON/XML validation, duplicates, company creation/reuse and transactional rollback | emcorona; jumarque (UI) |
| Exports/previews | Filtered JSON/CSV/XLSX/ZIP output and original-file bundles where applicable | emcorona; jumarque (UI) |
| Public API | Ten CRUD operations with API key, JWT/role checks, rate limiting and OpenAPI | juagomez |
| Document assistant | Authorized catalogue reads and incremental SSE answers through LiteLLM or Ollama | juagomez; jumarque (AI/UI) |
| Notifications | Account and document/business-record event notifications through email and optional Telegram | juagomez; jumarque (integration) |
| Privacy controls | Personal-data JSON download and email-confirmed account deletion with documented retention scope | juagomez; jumarque (UI) |
| Design system | Shared palette, typography, SVG icons, controls, tables, feedback and modal components | jumarque |
| Health/recovery | Liveness/readiness, status interface, scheduled backups, retention and restoration tooling | alexigar; jumarque (UI/infrastructure) |

### Document permissions and deletion

| Operation | Backend access |
| --- | --- |
| Upload | ADMIN, DOCUMENT_MANAGER, USER |
| Preview/download | ADMIN, DOCUMENT_MANAGER and DOCUMENT_READER: all documents; USER: owned documents |
| Delete documents | ADMIN, DOCUMENT_MANAGER |
| Import/export business records | ADMIN, DOCUMENT_MANAGER |

Preview uses `GET /api/documents/{file_id}/view`; `?download=true` requests an attachment. `DELETE /api/documents/{file_id}` returns `204` when cleanup completes, `202` when physical cleanup remains queued, `404` when neither document nor pending cleanup exists, or `409` for a lock conflict.

Cleanup reserves each attempt before filesystem access, up to five persisted attempts. Exhausted records remain available for operational review.

## D.6 Modules

**Module coverage: 15 modules — 3 Major × 2 points + 12 Minor × 1 point = 18 points.** The subject requires 14 points; the selected scope provides 4 additional points.

| Category | Selected module | Type | Points | Delivery status | Contributors | Implementation and justification |
| --- | --- | --- | :---: | --- | --- | --- |
| Web | Backend Framework | Minor | 1 | Complete | juagomez | FastAPI routes, dependencies, typed contracts and OpenAPI structure the document API. |
| Web | ORM | Minor | 1 | Complete | juagomez | SQLModel/SQLAlchemy maps entities and supports repository queries, relationships and transactions. |
| Web | Advanced Search | Minor | 1 | Complete | juagomez; jumarque | Filters, sorting and pagination make document/business collections usable, with ownership restrictions. |
| Web | File Upload and Management | Minor | 1 | Complete | emcorona; jumarque | Multiple types, client/server validation, secure storage, preview/download, progress feedback and deletion cover the original-file lifecycle. |
| Web | Public API | Major | 2 | Complete | juagomez | Ten documented invoice/delivery-note CRUD operations provide external access with API key, JWT permissions and rate limiting. |
| Web | Notification System | Minor | 1 | Complete | juagomez; jumarque | Email/Telegram report creation, update and deletion events. Delivery failures are handled separately from committed operations. |
| Web | Custom-made Design System | Minor | 1 | Complete | jumarque | Palette, typography, icons and at least ten reusable UI components keep forms, tables, feedback and dialogs consistent. |
| User Management | Advanced Permissions | Major | 2 | Complete | juagomez; jumarque | Four roles, user CRUD and role-specific views/actions protect administration and document operations. |
| User Management | Two-Factor Authentication | Minor | 1 | Complete | juagomez; jumarque | Email OTP supports login and enable/disable workflows with expiry, attempt limits and one-time consumption. |
| User Management | Remote Authentication with OAuth 2.0 | Minor | 1 | Complete | juagomez; jumarque | Google OAuth provides remote authentication and account association alongside local login. |
| Artificial Intelligence | Complete LLM System Interface | Major | 2 | Complete | juagomez; jumarque | User questions trigger authorized catalogue reads and streamed model answers, with request limits, connection/error handling and runtime switching between LiteLLM and local Ollama (`/api/settings/ai`). |
| Artificial Intelligence | Image Recognition and Tagging | Minor | 1 | Complete | jumarque; juagomez | OCR and AI classify scanned invoices/delivery notes and extract fields for human review. |
| Data and Analytics | Data Export and Import | Minor | 1 | Complete | emcorona; jumarque | Validated structured imports and filtered exports exchange business records with other tools. |
| Data and Analytics | GDPR Compliance Features | Minor | 1 | Complete | juagomez; jumarque | Personal-data export, confirmed self-deletion and a privacy policy expose account controls and explain retained records. |
| DevOps | Health Checks, Status, Backups and Disaster Recovery | Minor | 1 | Complete | alexigar; jumarque | Health/status, scheduled and on-demand SQL-and-document archives (`/api/backups`), retention and restoration support recovery. |
| **Total** | **15 modules** | **3 Major + 12 Minor** | **18** | | | **14 required + 4 additional points** |

Only the backend framework Minor is counted: Vanilla JavaScript and Tailwind do not add a frontend framework module. The document assistant is counted under the LLM interface module. All selected modules come from the subject catalogue; no custom module is claimed.

Mandatory requirements—team roles, documentation, containers, HTTPS, database structure, authentication, input validation, multiuser behavior, responsive styling and accessible privacy/terms pages—are separate from module points.

## D.7 Individual Contributions

### juagomez — Product Owner and Developer

- Defines product scope, priorities and acceptance expectations.
- Develops FastAPI routing, typed contracts, SQLModel entities, repositories and business-record CRUD.
- Implements local authentication, invitations, email OTP, Google OAuth, user administration and authorization.
- Develops API-key protection/rate limiting, notifications and personal-data/account-deletion services.
- Refines extraction/chat services and dedicated AI clients.
- **Challenge and approach:** natural-language access must preserve permissions. Typed catalogue operations apply the requesting user's authorization before retrieving model context.

### emcorona — Project Manager and Developer

- Coordinates roadmap tracking, integration follow-up and release preparation.
- Implements CSV/JSON/XML import validation, duplicates, company lookup/creation and rollback.
- Implements JSON/CSV/XLSX/ZIP exports, previews and original-file handling.
- Develops authenticated original preview/download and cascade deletion with persistent cleanup.
- Prepares regression suites, manual HTTPS checks, sample files and technical documentation, including antivirus regression coverage.
- **Challenge and approach:** database deletion and filesystem deletion cannot share a transaction. Metadata and a cleanup record are committed together; physical deletion uses persisted, bounded retries.
- **Challenge and approach:** invalid imports must not leave partial records. Business data and newly created companies share a transaction that can be rolled back.

### jumarque — Technical Lead and Developer

- Defines/integrates container topology, Nginx HTTPS and application services.
- Implements Vault provisioning and installation encryption-key integration.
- Develops file-security integration, OCR/AI processing and LiteLLM/Ollama connectivity with dynamic provider switching.
- Develops the frontend/design system, dashboard, intake/review workflows and streamed chat presentation.
- Connects frontend actions to authentication, document, business-record and operational APIs.
- **Challenge and approach:** OCR compatibility and resource use in containers. CPU runtime flags, lazy initialization and image preprocessing address these concerns.
- **Challenge and approach:** extraction and chat need different model response contracts. Dedicated clients handle strict complete JSON and incremental streaming respectively.

### alexigar — Developer

- Develops containerized scheduled backups and PostgreSQL dump tooling.
- Extends archives to include stored originals alongside relational data.
- Implements retention and archive validation/restoration workflows.
- Contributes health and operational scripts.
- **Challenge and approach:** database records and physical originals must be recovered together. Combined SQL/storage archives address both layers, while the installation encryption key is preserved separately.
