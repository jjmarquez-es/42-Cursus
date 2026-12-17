# API Reference

The API uses HTTPS through Nginx. Interactive contracts, parameters and request bodies are available at `/api/docs` (also `/docs`), ReDoc at `/redoc`, and the generated schema at `/openapi.json`.

Sources: [routes](../src/backend/services/core/routes.py), [router registration](../src/backend/main.py) and [authorization](../src/backend/services/auth/authorization.py). The running schema is the authoritative contract; `src/openapi.json` is a static snapshot.

## Interactive documentation

| Address | Purpose |
| --- | --- |
| `/api/docs` or `/docs` | Swagger UI for inspecting contracts and making requests with explicitly configured credentials. |
| `/redoc` | ReDoc reference view, served by a custom FastAPI route with a pinned 2.5.1 JavaScript bundle from jsDelivr. |
| `/openapi.json` | Generated OpenAPI schema shared by both interfaces. |

Nginx proxies `/docs` to backend `/api/docs`, and forwards `/redoc` and `/openapi.json` to their corresponding backend routes. The custom ReDoc route is excluded from the schema. Browser access to jsDelivr is required to load its JavaScript; a blank ReDoc page does not by itself establish an API outage. See [Operations](operations.md#interactive-documentation) for checks.

## Authentication

Protected application routes require `Authorization: Bearer <access_token>` and an active account. Public integration routes additionally require `X-API-Key`; they retain the same resource permissions.

The public quota is shared per backend process, with template defaults of 60 requests per 60 seconds. Chat has an independent limit of 10 requests/minute. Exceeded quotas return `429` and `Retry-After`.

Use [permissions](permissions.md) for role and ownership rules. Keep credentials out of saved examples and reports.

## Password policy

New passwords must contain 8–128 characters and at least one character from each group:

- Uppercase ASCII letter (`A–Z`).
- Lowercase ASCII letter (`a–z`).
- Digit (`0–9`).
- ASCII punctuation symbol, such as `!`, `@`, `#`, `-` or `_` (Python's `string.punctuation`).

Other characters may be included, but spaces, accented letters and emoji do not satisfy these required groups. Passwords are validated without trimming or modifying them.

This policy applies to invitation registration (`POST /api/auth/register`), administrative account creation (`POST /api/users/admin`), administrative reset (`PATCH /api/users/admin/{user_id}/password`), own password changes (`PATCH /api/users/me/password`) and bootstrap administrator creation. Invalid new passwords in these API request bodies return 422. Own password changes also require the current password; an administrator reset does not.

The complexity check applies to newly chosen passwords, not login or the current password supplied during a change. Existing passwords are not automatically replaced by this policy.

The backend enforces the [shared domain validator](../src/backend/domain/user.py) through [request contracts](../src/backend/services/users/contracts.py) and [bootstrap validation](../src/backend/services/users/bootstrap_admin.py). Browser forms use the [shared client validator](../src/frontend/js/ui_components.js); direct API requests remain subject to server validation.

## Resource groups

| Group | Routes and behavior |
| --- | --- |
| Registration | `POST /api/auth/invite` (ADMIN) and `/api/auth/register` (valid invitation code). Reinviting renews the invitation. |
| Authentication | `POST /api/auth/login`, `/api/auth/2fa/verify` and `/api/auth/logout`. JWT expiry follows configuration; client logout does not create a server-side revocation list. |
| 2FA | `GET /api/auth/2fa/status`; `POST /api/auth/2fa/enable`, `/api/auth/2fa/enable/verify`, `/api/auth/2fa/disable`, `/api/auth/2fa/disable/verify`. |
| Google | `GET /api/auth/google/login`, `GET /api/auth/google/callback`; `POST/DELETE /api/auth/google/link`; `GET /api/auth/google/link/callback`. Linking supports a JSON authorization URL for popup clients; see below. |
| User administration | `GET/POST /api/users/admin`; `GET/PATCH/DELETE /api/users/admin/{user_id}`; PATCH subpaths `/email`, `/role`, `/status`, `/password`. |
| Own account | `GET/PATCH /api/users/me`, `PATCH /api/users/me/password`. |
| Privacy | `GET /api/users/me/data`; `POST /api/users/me/deletion/request` and `/api/users/me/deletion/confirm`. |
| Document search | `GET /api/documents`: text, type, status, dates, ordering and pagination, scoped by authorization. |
| Originals | `POST /api/documents/upload`; `GET /api/documents/{file_id}/view`, with `download=true` for attachments; `DELETE /api/documents/{file_id}`. |
| Extraction and confirmation | `POST /api/documents/{file_id}/extract` and `/api/documents/{file_id}/save`; save payload discriminates INVOICE/DELIVERY_NOTE. |
| Import | `POST /api/documents/import`, with multipart file and `format` / `entity_type` query parameters. |
| Export | `GET /api/documents/export`, with format, entity, dates and CIF filters. |
| Invoices | GET/POST collection `/api/invoices`; GET/PUT/DELETE item `/api/invoices/{invoice_id}`. Includes invoice lines. |
| Delivery notes | GET/POST collection `/api/notes`; GET/PUT/DELETE item `/api/notes/{delivery_id}`. |
| Assistant | `POST /api/chat/ask?query=...`, returning server-sent events. |
| Health | Public `GET /api/healthy_system/live`; ADMIN `/api/healthy_system/admin_live` and `/api/healthy_system/ready`. |
| Notification checks | ADMIN `POST /api/healthy_system/test_email` and `/api/healthy_system/test_telegram`. These send messages. |

## Google OAuth

Google configuration is loaded from Vault at startup. With all four Google fields empty, local authentication remains available and attempts to start Google authentication return 503. If enabling the provider, configure both registered callback URLs and the exact FRONTEND_ORIGIN.

1. Sign in locally and link a Google identity from Profile. Google sign-in resolves an existing active local account through the linked `sub`; it does not register an account just by matching an email address.
2. `GET /api/auth/google/login` starts sign-in with an authorization redirect. Its callback returns HTML that posts the outcome to the opener and closes the popup.
3. `POST /api/auth/google/link` requires a Bearer JWT. With `Accept: application/json`, a successful request returns HTTP 200 and `{"authorization_url": "https://..."}`. Without that Accept value, the route returns the provider redirect response. The frontend requests JSON, opens a popup in the click handler and navigates it to authorization_url.
4. Linking finishes through `GET /api/auth/google/link/callback`. Both callbacks send a `google-auth-result` message containing `success` and `data` to FRONTEND_ORIGIN. Login data contains either an access token or `requires_2fa` plus `challenge_id`; the latter must be completed through `POST /api/auth/2fa/verify`.
5. `DELETE /api/auth/google/link` removes the current account's association and returns 204. Repeated/conflicting linking operations can return 409.

Popup clients must retain the session cookie used for OAuth state and verify message origin before accepting a result. Provider cancellation, invalid state and unavailable configuration are error cases; opening the provider page alone does not establish a linked account or session.

## Public integration API

| Method | Invoices | Delivery notes |
| --- | --- | --- |
| GET | `/api/public/invoices` | `/api/public/notes` |
| GET | `/api/public/invoices/{invoice_id}` | `/api/public/notes/{delivery_id}` |
| POST | `/api/public/invoices` | `/api/public/notes` |
| PUT | `/api/public/invoices/{invoice_id}` | `/api/public/notes/{delivery_id}` |
| DELETE | `/api/public/invoices/{invoice_id}` | `/api/public/notes/{delivery_id}` |

Creation returns 201. Business-record deletion returns 204 and preserves the associated original. PUT replaces editable fields according to its contract. Document deletion is a separate operation with cascading relationships.

## Upload, import and export

Originals undergo type/size checks and ClamAV scanning before acceptance. A detected threat returns 422 and is quarantined; scanner unavailability returns 503. Identical content uploaded by its owner returns the existing ID; content belonging to another owner is rejected.

Default limits are 5 MiB for originals and 10 MiB/10,000 records for structured imports. Imports accept `csv`, `json` or `xml` and entity `invoices` or `delivery_notes`. Company creation/reuse and business records share a batch transaction. Unified browser intake detects invoice imports through `invoice_number` + `emitter_cif`, or delivery notes through `delivery_reference_number` + `supplier_cif`, in the first 4 KiB of CSV/JSON/XML. Other files with those extensions are rejected before AI extraction; direct import requests still undergo the full server-side schema checks.

Export formats are `csv`, `excel` (XLSX), `json`, `zip` and `preview`. Original-file and business-record flows are distinct. See [examples](examples/README.md).

Preview/download responses set `no-store`, `nosniff` and inline/attachment disposition. Document DELETE returns 204 when cleanup completes or 202 when physical cleanup remains queued, 404 when no document/queue entry exists, and 409 for a conflict. Cleanup has five persisted attempt reservations.

## Streaming

The assistant emits `data:` JSON events with type `meta`, `token` or `error`, then `data: [DONE]`. It interprets a typed catalogue, applies backend authorization and uses retrieved context for an answer. USER is limited to metadata of owned documents.

The model is selected in configuration; no `/api/chat/model` endpoint exists. A connection error is reported to the client so the user can submit again.

## Errors and privacy

Common responses include 401 for missing/invalid identity or API key, 403 for denied permissions, 409 for conflicts, 413 for size, 415 for format, 422 for validation/threats depending on route, 429 for quota and 5xx for service failures.

Account deletion does not automatically erase business documents, backups or external messages. See [privacy](privacy.md). Use [manual checks](testing/manual-checks.md) to verify complete behavior rather than inferring it from a documentation-page response.
