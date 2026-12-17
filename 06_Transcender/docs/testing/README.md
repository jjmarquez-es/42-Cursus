# Testing

io_moon provides anonymous HTTPS smoke checks, isolated regression suites and synthetic sample preparation. Run the helper from the repository root:

```bash
python3 src/backend/tests/run_checks.py smoke \
  --ca src/deployment/certs/IO_moon.crt

python3 src/backend/tests/run_checks.py regression
```

## Launcher modes

The launcher requires exactly one mode: `smoke`, `regression` or `prepare`.

| Mode | Purpose | Requirements |
| --- | --- | --- |
| `smoke` | Anonymous HTTPS GET requests: public pages, liveness and rejection of unauthenticated access. No login, writes, email or AI calls. | Running application and a trusted certificate. |
| `regression` | Run automated suites to detect failures in covered behavior after code changes. Runs all five suites below by default. | Dependencies and isolation specified for each suite below. |
| `prepare` | Generate synthetic files and a blank manual-test register; does not execute tests, upload files or access Docker/the database. | Python 3; optional `--images` requires `pdftoppm`. |

## Regression suites

A suite groups tests for a particular feature. `antivirus`, `import`, `upload`, `view` and `delete` are suite names within `regression`, not launcher modes. `--suites` is available only in this mode.

| Suite | Purpose | Requirements |
| --- | --- | --- |
| antivirus | Adapter/upload behavior and failure handling with simulated collaborators | Built backend image; isolated container without network. |
| import | Parsing, validation, company handling, persistence and rollback | Running backend and PostgreSQL permission to create temporary databases. |
| upload | Size boundaries, MIME, permissions, duplicates, concurrent uploads, rollback/cleanup and post-commit notification failures | Running backend, CREATEDB permission and temporary storage; real MIME/Fernet, simulated ClamAV and notifications. |
| view | Original-file bytes, response headers, access and failures | Running backend, temporary database/storage and simulated external collaborators. |
| delete | Cascades, locks, cleanup attempt limits and retries | Running backend and temporary database/storage. |

Regression reports are created in a new temporary directory. Tests use their own resources; abrupt interruption can leave temporary databases requiring inspection. Do not remove unrelated databases or reset the application to recover a test.

Run all five suites, or select one or more suites:

```bash
python3 src/backend/tests/run_checks.py regression
python3 src/backend/tests/run_checks.py regression --suites upload
python3 src/backend/tests/run_checks.py regression --suites antivirus upload view delete
```

Exit status is 0 for successful checks, 1 for failed checks, 2 for preparation errors and 130 for interruption. Read the generated reports and limitations before interpreting a result.

The [upload suite](../../src/backend/tests/run_upload_suite.py) reads only the database connection block from Vault during setup, then blocks Vault access. It creates a uniquely named PostgreSQL database, synthetic users/documents, temporary storage and a generated encryption/JWT key. It checks responses, durable metadata, encrypted bytes and cleanup; failure injection includes a real flush before rollback and a pre-commit failure. Concurrent duplicate tests synchronize the initial hash lookup, using independent sessions and ASGI clients. They exercise the real PostgreSQL unique constraint. Notification failures must preserve the committed document and return success; a failing assertion remains a regression failure. This does not cover ambiguous network loss during commit, HTTPS, login/2FA, live scanning or message delivery. The antivirus adapter battery remains separate.

Fixed and validated on 2026-12-14: failures from `notify_document_change_async` after commit are logged while the upload returns success and preserves the database row and encrypted file. The upload suite passed all 23 tests, including both notification failure cases.

## Synthetic sample preparation

```bash
python3 src/backend/tests/run_checks.py prepare
python3 src/backend/tests/run_checks.py prepare --images
```

Preparation writes files and a blank case register to a new directory without accessing Docker, the database or the application. Optional PNG/JPEG rendering needs `pdftoppm`. `--output /path/to/new-directory` selects a new destination; existing output directories are not overwritten.

Prepared imports use unique references to avoid accidental duplicates between runs. Reimporting the same accepted input is useful for duplicate checks. Company identifiers can be selected with `--emitter-cif` and `--receiver-cif`.

## Manual and integration testing

Normal `make` startup does not insert sample accounts or business records. Use the configured bootstrap administrator and create test accounts through the application, or explicitly run `make seed` in a selected test environment. Keep seeding separate from startup and from anonymous smoke checks.

The demonstration data generators are [seed.py](../../src/backend/tests/seed.py) and [seed_test_data.py](../../src/backend/tests/seed_test_data.py), under `src/backend/tests/`. They insert demonstration records into the configured database and write associated sample documents to storage; they do not execute tests. `make seed`, run from `src/`, invokes `deployment/scripts/seed_datas.sh`, which runs `tests/seed_test_data.py` inside the backend container. Use these generators only when you intend to populate the selected environment with demonstration data.

Use [manual-checks.md](manual-checks.md) for scenario IDs/acceptance criteria and [workflows.md](workflows.md) for the main application journeys. [Examples](../examples/README.md) include valid and invalid inputs.

Check live OCR/inference, Google authentication, mail/Telegram delivery, multiuser concurrency, browser behavior and complete backup recovery independently from isolated suites. Record commit, configuration, expected behavior, observed result and evidence. A smoke success or a simulated collaborator does not establish a complete integration result.

Use synthetic accounts/data. Recovery, induced service outages and concurrency involving the last administrator belong in an isolated environment. A second clone alone does not isolate fixed Compose container names and ports.
