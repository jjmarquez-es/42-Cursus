# Architecture

io_moon consists of a browser frontend, a modular FastAPI backend and supporting services orchestrated with Docker Compose.

```text
Browser (HTML / JavaScript / Tailwind)
                  |
                HTTPS
                  |
                Nginx
                  |
               FastAPI
       ___________|________________________
      |           |            |           |
 PostgreSQL     Vault        ClamAV      LiteLLM
      |           |                        |
 Business     Secrets and              Remote inference
 records      encryption key

Supporting services: Mailpit, Adminer, scheduled backup container
Persistent data: PostgreSQL volume, doc_storage/, backups/
```

The [README architecture diagrams](../README.md#architecture-and-processing) show service interactions and the document/import workflows. This guide explains their lifecycle and persistence boundaries; [Operations](operations.md) provides commands and recovery procedures.

## Components

- **Frontend:** static HTML, Vanilla JavaScript and compiled Tailwind/custom CSS. Nginx serves the pages and proxies `/api/` requests.
- **Backend:** FastAPI routes delegate to services, domain contracts and repositories. Pydantic validates contracts; SQLModel/SQLAlchemy manages database access and transactions.
- **PostgreSQL:** users, invitations, authentication challenges, documents, cleanup queue, companies, invoices, invoice lines and delivery notes. LiteLLM has its own database.
- **Vault:** central application credentials loaded into backend memory. Private bootstrap configuration also exists in the environment.
- **ClamAV:** network-stream scanning before original-file acceptance.
- **LiteLLM:** a common API for document extraction and chat clients, connected to the configured remote model.
- **Supporting services:** Mailpit receives demonstration email, Adminer provides database administration and the backup container schedules database/document archives. Optional Google OAuth and Telegram communicate with external providers.

Backend routes, application services and repositories are layers of one FastAPI application. OCR and format readers execute in that backend, rather than in a separate OCR service. Nginx serves the frontend and proxies the API and administrative interfaces; PostgreSQL, Vault, ClamAV, LiteLLM and operational services run in separate containers.

Sources: [Compose](../src/docker-compose.yml), [backend entry point](../src/backend/main.py), [schema](../src/deployment/db/init_schema.sql) and [ORM models](../src/backend/repository/db_models.py).

## Startup and persistence

Startup has two stages:

1. **Deployment initialization:** the Makefile prepares TLS certificates and frontend styles, builds images, starts PostgreSQL/Vault, provisions secrets and starts the remaining services. Compose health dependencies delay backend startup until PostgreSQL and Vault are healthy; Nginx waits for backend health.
2. **Backend initialization:** FastAPI loads mandatory Vault blocks, validates settings and the encryption key, configures optional Google OAuth, prepares storage directories, verifies PostgreSQL connectivity and creates the configured initial administrator only if no ADMIN exists. A failure during mandatory initialization prevents normal application startup.

After initialization, a background worker retries queued document deletions immediately and between 60-second waits. Shutdown signals that worker, waits for an active cleanup to finish, closes database resources and clears the in-memory Vault cache.

The database engine checks connectivity before publishing its shared connection pool and uses pool pre-ping for stale connections. PostgreSQL initialization SQL creates tables when the database volume is first initialized; backend startup is not an automatic migration of an existing volume.

Sample seeding is independent: `make seed` invokes the sample-data script, while normal `make` startup does not.

Persistence has four separate boundaries:

| Resource | Storage | Lifecycle |
| --- | --- | --- |
| Application records and LiteLLM database | PostgreSQL named volume | Survive container recreation while the volume is retained. |
| Originals, quarantine and temporary working files | Host-mounted `doc_storage/` | Independent of the PostgreSQL volume; extraction normally removes its temporary files after use. |
| Backup archives | Host-mounted `backups/` | Retained separately from live storage, subject to backup retention and explicit cleanup. |
| Vault secrets | Development-mode Vault memory | Lost when Vault is recreated; reprovisioning requires the same private configuration and encryption key. |

Service recreation is therefore different from data reset. See [service lifecycle](operations.md#service-lifecycle) for the effects of individual Make targets.

## Original-document lifecycle

1. An active authorized account uploads a file.
2. The backend validates declared/actual MIME and size, scans with ClamAV and computes SHA-256 for deduplication.
3. Accepted originals are encrypted with Fernet and registered with an owner. Threats are isolated; scanner errors prevent acceptance.
4. Extraction checks access and locks the document, decrypts into temporary storage and reads text through format readers or OCR.
5. The remote model returns structured data. Parsing requires a complete JSON object and finite numeric values.
6. A user reviews fields before confirming invoice/delivery-note persistence and company relationships.
7. Temporary extraction files are cleaned up and notifications follow committed operations.

Native PDF text is preferred; sparse-text PDF fallback performs OCR on the first page. Uploaded-format acceptance and extraction support are distinct. The browser inspects the first 4 KiB of CSV/JSON/XML for the supported import keys; files without those keys are rejected by unified intake instead of being sent to AI extraction.

## Structured imports and exports

CSV/JSON/XML imports create business records through schema validation and a batch transaction. Missing companies can be created/reused by CIF in that transaction. These imports do not create an original file automatically and do not use the original-file antivirus pipeline.

Exports support filtered JSON, CSV, XLSX, ZIP and preview responses. ZIP can include accessible originals. See [examples](examples/README.md) and [API](api.md).

## Access, encryption and deletion

The installation shares one `APP_ENCRYPTION_KEY` for original contents and selected text fields. Role/ownership authorization provides application access boundaries; this is not a per-organization key hierarchy.

### Document deletion and cleanup

Deleting a source document cascades to associated invoice/delivery-note records and invoice lines. Companies remain. Database deletion and a cleanup record commit together, before the backend attempts physical file removal. This persisted record allows cleanup to continue after a restart without restoring the deleted business records.

| Response | Meaning |
| --- | --- |
| 204 | Metadata deletion and physical cleanup completed. |
| 202 | Metadata was deleted; physical cleanup remains pending. |
| 404 | Neither the document nor a pending cleanup record exists. |
| 409 | A database lock prevents the operation from proceeding. |

Cleanup has at most five persisted attempt reservations, including the initial attempt. A reservation commits before filesystem access, so an interruption after reservation consumes an attempt. Lock conflicts do not consume an attempt. Exhausted records remain for administrative review; restarting the backend does not reset their counters.

Deleting a business record preserves its source document. Deleting an account clears its ownership association while business documents remain. These are separate operations; see [permissions](permissions.md) and [privacy](privacy.md).

## Backup and recovery boundaries

The scheduled backup service combines a dump of the application database with the mounted `/storage` contents in one archive. Storage includes any quarantine or temporary files present at backup time. The archive excludes cluster roles, `litellm_db`, Vault secrets and the private environment file. Preserve the matching `APP_ENCRYPTION_KEY`, `LITELLM_SALT_KEY` and configuration separately: restoring encrypted bytes without the original key does not make the documents readable.

Recovery must restore both the database references and their corresponding stored files. Before confirmation or data replacement, the restore script requires a readable `src/.env` and an application encryption key with the expected format; this is not verification of the original key or its decryption capability. It stops the backend, replaces storage, closes other connections to the application database using `datname = current_database()`, recreates/imports that database and restarts the backend. These steps are sequential rather than one atomic transaction across database and filesystem; a failed restore requires identifying the completed phase before proceeding.

Validate recovery in an isolated deployment by checking readiness, account access, business relationships, document decryption and the SHA-256 of a known original. A valid archive or a successful SQL import alone does not establish complete recovery. See [Operations](operations.md#recovery-environment) for configuration/key preconditions, isolation requirements and the restore/verification procedure.

## Model access

Document extraction sends extracted text to the configured remote service. Chat maps questions to a typed catalogue, applies backend authorization and retrieves permitted context before generating a streamed response. The model does not execute unrestricted generated SQL.

A USER can query metadata of their own documents; other roles have the catalogue scope permitted by the application services. API and chat quotas reside in memory per backend process.
