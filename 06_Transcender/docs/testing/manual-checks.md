# Manual Checks

Use synthetic accounts and records in an environment reserved for testing. Record the version, inputs, outcome and relevant evidence for each scenario. These criteria define expected behavior; they do not represent executed results.

## Setup and browser behavior

| ID | Scenario | Expected behavior |
| --- | --- | --- |
| PRE-03 | Follow the documented features, setup and technical references. | Instructions match application paths/contracts and link to the relevant guides. |
| PRE-06 | Open Swagger at `/api/docs` and `/docs`, ReDoc at `/redoc`, and the schema at `/openapi.json`. | Both interfaces render the generated API contract; ReDoc loads its pinned 2.5.1 bundle from jsDelivr without browser errors. HTML success alone is insufficient. |
| PRE-04 | Start from a clean, separately isolated deployment; seed only as a separate requested step. | Services start without automatic sample seeding; configured bootstrap ADMIN is available when no administrator existed. |
| PRE-05 | Inspect files intended for version control. | Private configuration, tokens and operational data are excluded. |
| WEB-01 | Navigate landing, dashboard, profile, users, settings and chat in supported Chrome. | Useful navigation without unexplained application errors or failed requests. |
| WEB-02 | Repeat main flows at desktop/mobile sizes and with keyboard navigation. | Readable controls/tables, visible focus and accessible operations. |
| WEB-03 | Open both legal pages with and without a session. | Public pages are accessible and contain relevant product information. |
| WEB-04 | Build and load shared styles. | Tailwind/custom CSS is reproducible and used by the interface. |
| SEC-01 | Inspect a protected action's browser network request. | HTTPS without mixed content; development certificate behavior is understood. |
| SEC-02 | Inspect password verification and account persistence. | Password hashes are used rather than stored plaintext passwords. |
| SEC-03 | Submit empty/invalid/oversized values from UI and directly to API. | Client/server validation, understandable errors and no partial writes. |
| SEC-04 | Submit SQL/HTML-like text through test fields. | No access expansion, HTML/script execution or data corruption. |
| DB-01 | Follow a business record and its relations in the database. | Keys, transactions and cascade behavior match the schema. |

## Accounts and permissions

| ID | Scenario | Expected behavior |
| --- | --- | --- |
| AUTH-10 | Invite/register/sign in; repeat with used codes, wrong credentials and inactive account. | Valid registration/access; invalid attempts rejected. |
| AUTH-11 | Use correct, wrong, expired and reused login OTPs; exercise resend/attempt limits. | No full session before verification; expiry, single use and limits enforced. |
| AUTH-12 | Enable/disable 2FA and sign in again. | State persists and changes the login flow with required verification. |
| AUTH-13 | Link/unlink from Profile; request the link with JSON Accept and without it; sign in through Google, including 2FA, cancellation and invalid state. | JSON returns authorization_url; fallback redirects; popup outcome establishes a session only after required checks. Unconfigured provider is handled. |
| AUTH-15 | In invitation registration, ADMIN creation/reset and Profile password changes, submit passwords of 7 and 129 characters, then omit each required group in turn; repeat directly against the API. Test valid passwords of 8 and 128 characters containing all four groups. | Invalid new passwords are rejected (API 422) without account/password changes; valid boundaries are accepted. Spaces, accented letters and emoji do not substitute for ASCII uppercase/lowercase, digits or punctuation. |
| AUTH-16 | Change a synthetic account password using the correct and an incorrect current password; reset it as ADMIN. Sign in with an existing password lacking a required complexity group. | Own change requires the correct current password; ADMIN reset does not require it. Complexity applies to the new password, not login/current-password verification. |
| AUTH-17 | In a clean isolated deployment without an administrator, bootstrap with a password missing a required group, then with a valid one. | Invalid bootstrap password prevents administrator creation with an error; a valid configured password permits creation. See the [policy](../api.md#password-policy). |
| AUTH-14 | Log out, navigate back, reload and revisit protected pages. | No new UI operations without a valid session; token expiry behavior matches configuration. |
| ROLE-01 | ADMIN creates/invites, edits, changes role/state and deletes a test account. | Correct persistence and controls in UI/API. |
| ROLE-02 | Repeat administrative operations as each non-admin role. | Server rejects unauthorized operations even if a request is forced. |
| ROLE-03 | Change a user's permissions/state while their session remains open. | Subsequent operations use the current account role/state. |
| ROLE-04 | Attempt to remove/deactivate/demote the last active ADMIN. | At least one active administrator remains. |
| CONC-01 | Run USER A/B simultaneously in separate browser profiles. | Independent sessions and owned-document scope. |
| CONC-02 | Verify the same OTP concurrently, then replay it. | Only one successful consumption; replay rejected. |
| CONC-03 | Two administrators concurrently remove each other's active-admin status. | At least one active administrator remains without unhandled failures. |
| CONC-04 | Concurrently extract/save a document or import the same batch. | Consistent records, no partial writes and understandable conflicts. |

## Documents and data exchange

| ID | Scenario | Expected behavior |
| --- | --- | --- |
| DOC-01 | Upload PDF/PNG/JPEG through the permitted roles. | Valid files accepted, useful processing feedback and persisted state. |
| DOC-02 | Preview/download each original and compare SHA-256. | Matching bytes, correct MIME/disposition, no-store and nosniff. |
| DOC-03 | Access another USER's original by known ID; repeat without a token/inactive. | Ownership/authentication enforced by the server. |
| DOC-04 | Upload empty, disguised, oversized and mismatched-MIME inputs. | Appropriate rejection without accepted record or abandoned temporary file. |
| DOC-05 | Upload identical bytes as owner and as another user. | Existing ID for owner; conflict for another owner; no duplicate record. |
| DOC-06 | Extract a text PDF and an image, correct a field and confirm. | Real text/OCR processing, editable review and persisted confirmed fields. |
| DOC-07 | Combine filters, dates, ordering and pagination. | Correct subsets/totals and no missing/repeated rows across pages. |
| DOC-08 | Delete a test document with business records and lines. | Document/related records removed, companies retained; final 204 then 404. |
| DOC-09 | Simulate failed physical cleanup in isolation. | 202 is presented as pending; retries are bounded and records consistent. |
| DOC-10 | Concurrently upload identical bytes as the same owner. | One consistent registered document without unhandled errors. |
| AV-01 | Run isolated antivirus cases; test a prepared official harmless scanner sample separately. | Simulated scope understood; real scanner test rejects/quarantines without acceptance. |
| AV-02 | Make ClamAV unavailable in isolation, then recover it. | Safe rejection during outage; successful clean-file acceptance after recovery. |
| DATA-01 | Import both entities in CSV/JSON/XML, including missing companies. | Valid records and correct company creation/reuse. |
| DATA-02 | Reimport an accepted batch. | Duplicate policy enforced without new copies or partial records. |
| DATA-03 | Import a batch with a later invalid row and malformed JSON. | Whole-batch rollback, including newly created companies. |
| DATA-04 | Import with denied roles, excessive size or invalid format/parameters; select free-form CSV/JSON/XML in unified intake. | Server rejects invalid direct imports; browser rejects missing detection keys before AI extraction, without writes. |
| DATA-05 | Export both entities as JSON/CSV/XLSX. | Correct rows, dates and amounts; numeric spreadsheet cells. |
| DATA-06 | Export ZIP with a known original, filters and empty results. | Valid index/attachments, matching original hash and defined empty structure. |
| DATA-07 | Export/preview through UI and API. | Complete flow and coherent shared filters. |

## Integrations, privacy and operations

| ID | Scenario | Expected behavior |
| --- | --- | --- |
| API-10 | Exercise public list/detail/create/replace/delete routes. | Documented contracts and correct authenticated CRUD behavior. |
| API-11 | Combine missing/invalid/valid API keys and JWTs with allowed/denied roles. | Only the permitted credential/role combination succeeds. |
| API-12 | Exceed quota and retry after its window in isolation. | 429, Retry-After and recovery. |
| NOTIF-01 | Create/update/delete sample records through covered flows. | Correct recipients and notification contents. |
| NOTIF-02 | Repeat completed deletion and simulate delivery failure. | No duplicate notices for nonexistent operations; committed state remains clear. |
| AI-01 | Ask catalogue questions with permitted data and streaming. | Incremental model answer without cross-owner disclosure. |
| AI-02 | Exercise empty input, provider failure and request quota. | Useful errors, released loading state and effective limits. |
| PRIV-01 | Download personal data. | Readable own-account information without secrets or another user's data. |
| PRIV-02 | Request deletion; use wrong/expired and then valid codes. | Explicit confirmation, documented deletion/retention, notification and rejected replay. |
| PRIV-03 | Cancel deletion and request self-deletion as last active ADMIN. | No deletion on cancellation; last administrator protected. |
| DESIGN-01 | Inspect reusable components, tokens and actual page composition. | Shared implementation and coherent interface; usage matches the design guide. |
| ORM-01 | Follow a create/read operation from route to repository and model. | ORM relationships and transaction/rollback behavior match persistence. |
| OPS-01 | Compare public liveness, ADMIN readiness and the status page. | Process liveness and dependency readiness are distinct and correctly displayed. |
| OPS-02 | Inspect scheduled backups and retention. | Automated archives and documented retention behavior. |
| OPS-03 | In the isolated recovery environment only, check refusal with missing/unreadable `.env` or missing/malformed `APP_ENCRYPTION_KEY`, then restore database/storage with the original configuration and retrieve a previous original. | Invalid prerequisites stop the script before confirmation or data replacement. A correctly shaped key alone does not prove it is the original. Recovery with the matching key yields a decryptable original with the known SHA-256, usable records/relationships and readiness. |
