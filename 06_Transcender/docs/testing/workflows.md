# Application Workflows

Use the [examples](../examples/README.md), separate role accounts and unique business references. Capture expected/observed behavior without saving credentials. Scenario IDs and acceptance criteria are in [manual checks](manual-checks.md).

## Accounts

Start with the configured bootstrap administrator, which the backend creates when no administrator exists. Optional `make seed` provides sample accounts/business records; normal startup does not seed them. Invite a test account, receive its code, register and sign in. Confirm role changes affect subsequent operations in an existing session.

Profile exposes 2FA status/activation/deactivation, Google linking/unlinking, personal JSON download and confirmation-based account deletion. Security changes use their emailed challenge and verification endpoints.

For Google, first sign in locally and link the identity in Profile. The link request sends a Bearer token and `Accept: application/json`; expect authorization_url rather than a fetch-followed external redirect. The popup callback posts google-auth-result to the configured frontend origin. Google login opens a popup from the landing page and can return requires_2fa/challenge_id instead of a full session. Check cancellation, blocked popups, invalid state and incomplete provider configuration.

Use separate browser profiles for USER A/B. The browser's stored token does not automatically authorize Swagger; configure Swagger's own valid credentials when testing API calls.

## Original-document processing

1. Inspect the sample's visible invoice values.
2. Select an original through intake, drag/drop or camera input.
3. Observe upload and extraction separately in browser network requests.
4. Review/correct document type, reference, CIF, dates and amounts before save.
5. Reload and consult the persisted business record and original.
6. Repeat with image inputs to exercise actual OCR; a text PDF alone does not establish OCR behavior.

PDF/PNG/JPEG examples depict the same invoice. Assign distinct business references when saving all formats to avoid confusing a business duplicate with a file-format issue.

## Validation and original retrieval

Use empty, disguised and oversized samples. If the browser rejects an input, repeat a deliberately invalid request directly against the API to test server validation.

Preview with `/api/documents/{id}/view`; download with `?download=true`. Compare downloaded bytes with the input hash. Repeat as another owner and without a valid session.

Reupload identical bytes through upload alone to inspect deduplication independently from later extraction/save. Delete only reserved test records; 202 means physical cleanup remains pending, while 204 means cleanup completed.

## Structured imports and exports

Use `/api/documents/import` for documented invoice/delivery-note CSV/JSON/XML records. Check format/entity parameters in the browser's network request and verify persisted records after import. A structured import need not create an original in the document list.

Test company creation/reuse and a later invalid row that rolls back the batch. Reuse an accepted file to exercise duplicate handling. Test mixed intake batches and unsupported free-form CSV/JSON/XML independently from valid structured inputs. Browser detection checks the first 4 KiB for invoice_number/emitter_cif or delivery_reference_number/supplier_cif; unsupported structured files should appear as preflight errors without an AI extraction request.

Export both entities with filters and preview, including empty results. Inspect XLSX numeric cells and ZIP index/attachment hashes.

## Integrations and privacy

Exercise public CRUD with API key plus JWT/role, then quota behavior in a reserved environment. For chat, compare permitted catalogue answers and USER ownership scope, streaming and provider errors.

Inspect real message recipients/content in Mailpit or configured Telegram. A test-email button alone does not cover all business events.

Download personal data and delete a reserved account using its confirmation code. Verify the retained business documents described by the privacy policy. Record UI limitations separately from endpoint behavior.

## Operational recovery

Use the [operations guide](../operations.md) in a separately isolated environment. Verify both database recovery and decryption of a previous original with its matching key/hash. Do not induce outages or change storage permissions in a shared working environment to simulate a failure.
