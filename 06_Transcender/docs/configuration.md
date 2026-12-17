# Configuration

Copy [src/.env.example](../src/.env.example) to `src/.env` and configure private values before startup. The [root instructions](../README.md#b-instructions) describe the full setup. Never commit the private environment file.

## Environment and secret ownership

| Area | Configuration |
| --- | --- |
| Database | DB host, port, name, user and private password. |
| Vault | Private VAULT_TOKEN and the internal VAULT_ADDR. |
| Encryption | A valid Fernet APP_ENCRYPTION_KEY, preserved across restarts and recovery. |
| Accounts | Independent JWT_SECRET_KEY and TWO_FACTOR_SECRET_KEY; bootstrap administrator fields. |
| Sessions | OAUTH_SESSION_SECRET and the HTTPS FRONTEND_ORIGIN. |
| Public API | PUBLIC_API_KEY and shared request-window settings. |
| AI | ACTIVE_PROVIDER=litellm, proxy URL/model alias, local proxy API key, salt and independent remote credential. |
| Notifications | SMTP settings; optional Telegram bot/chat configuration. |
| Google | Matching client credentials, callbacks and enabled configuration loading. |
| Storage and limits | Storage directories, original/import sizes and maximum import records. |
| Backups | The image sets `Europe/Madrid` through `/etc/localtime` and `/etc/timezone`. Compose does not pass `TZ` to this service, so changing only `.env` has no effect on its timezone. Other container settings must also be mapped in Compose to take effect. See [Operations](operations.md#scheduled-and-manual-backups). |

The initialization script sources `.env` as shell configuration: quote spaces and shell-special characters.

## Bootstrap administrator password

`BOOTSTRAP_ADMIN_PASSWORD` must satisfy the [password policy](api.md#password-policy): 8–128 characters with an uppercase ASCII letter, a lowercase ASCII letter, a digit and an ASCII punctuation symbol. Quote the value in `.env`, taking shell interpretation into account. Bootstrap validates the password when creating the initial administrator; an invalid password stops that creation with an error. Changing this setting does not reset an existing administrator's password.

## Vault startup

The normal `make` startup invokes [init_vault.sh](../src/deployment/scripts/init_vault.sh) after starting PostgreSQL and Vault. The script locates `src/.env` relative to itself, checks that it is readable and syntactically valid, loads it and validates mandatory values before writing secrets. It waits for Vault and provisions KV v2 blocks. [VaultManager](../src/backend/infra/security/vault.py) loads those blocks into backend memory, including OAuth; [Settings](../src/backend/services/core/config.py) validates and exposes them.

`make` does not seed sample data. Backend startup verifies PostgreSQL and creates the configured bootstrap administrator only if no administrator exists. Optional `make seed` is a separate operation that can insert/update demo accounts and business records.

| KV path | Contents |
| --- | --- |
| `secret/IO_moon/encryption` | Installation Fernet key. |
| `secret/IO_moon/database` | PostgreSQL connection credentials. |
| `secret/IO_moon/auth` | Bootstrap administrator, JWT and 2FA secrets. |
| `secret/IO_moon/api_keys` | Public integration key. |
| `secret/IO_moon/ai` | LiteLLM provider, model and credentials. |
| `secret/IO_moon/notifications` | SMTP and optional Telegram fields. |
| `secret/IO_moon/oauth` | Google configuration and frontend origin. |

## Encryption-key lifecycle

APP_ENCRYPTION_KEY must be supplied by `src/.env`; the initializer clears any inherited value before loading that file. It attempts create-only provisioning with CAS=0, then always reads the stored value back and compares it. If creation or read-back cannot be verified, or the value differs, provisioning stops before other secret blocks are updated. An unsuccessful create attempt is not treated as proof that a secret exists or is absent. Existing encryption keys are never overwritten by this path.

Do not generate a replacement key to recover existing ciphertext. Preserve the matching APP_ENCRYPTION_KEY and private configuration separately from SQL/document archives. Preserve LITELLM_SALT_KEY for the proxy as well.

Vault runs in development mode without a persistent volume. Recreating it clears its secrets even if PostgreSQL and document storage survive. Reprovision the same configuration and verify backend startup/decryption.

## AI and Google

The active model alias is `qwen-gpu`, configured in [LiteLLM](../src/deployment/litellm/config.yaml). The backend-to-proxy key and proxy-to-remote credential are separate. OCR is local to the application environment; inference receives text/context remotely.

Google callbacks are `/api/auth/google/callback` and `/api/auth/google/link/callback` under the configured HTTPS origin. All Google fields can remain empty for local authentication.

The OAuth secret block is provisioned and loaded with the other required blocks. Empty Google values keep the provider disabled without preventing local authentication. When a client ID or secret is supplied, Settings requires the complete four-field configuration; an incomplete set fails startup validation. After changing those values, reprovision Vault and restart/recreate the backend so its cached configuration and OAuth client are refreshed.

The application uses Google scopes `openid email profile` and identifies linked accounts by Google `sub`. Linking starts from an active local account in Profile; Google sign-in requires that association. Set FRONTEND_ORIGIN to the exact browser origin, including scheme and any non-default port, because callbacks use it as the popup message target. See [Google OAuth](api.md#google-oauth) for responses and client behavior.

## Changing configuration

Update the public template without private values. For a new Vault secret, keep provisioning, loading and Settings access consistent. Review whether a backend/proxy restart is needed; memory caching does not imply live propagation to every process.
