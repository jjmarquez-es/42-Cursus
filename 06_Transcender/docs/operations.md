# Operations

Run commands from `src/`, where the Makefile, Compose configuration and private environment file reside. See the [installation instructions](../README.md#b-instructions) for initial setup.

## Service lifecycle

- `make` / `make up` build images, start PostgreSQL/Vault, provision secrets and start the remaining services. They do not seed sample accounts or business records.
- Backend startup creates the configured bootstrap administrator if no administrator exists. `make seed` separately invokes `deployment/scripts/seed_datas.sh` to insert/update optional sample accounts and business data; repeating that target can reapply demo account values.
- `make stop` / `make start` pause/resume existing containers without repeating that workflow.
- `make down` removes containers/networks while preserving database volumes and host storage. Recreating development-mode Vault clears its secrets and requires reprovisioning the same configuration.
- `make clean`, `make fclean` and `make re` delete data. Full cleanup also removes originals and backups. `make re` rebuilds after cleanup but does not invoke `make seed`.

Use the bootstrap credentials configured for the installation after a normal startup. Sample accounts are available only after explicit seeding or other account creation; startup success does not imply they exist.

## Health

```bash
docker compose ps
curl --cacert deployment/certs/IO_moon.crt \
  https://localhost/api/healthy_system/live
```

Public liveness returns `{"status":"alive"}`. It does not confirm dependency readiness. `/api/healthy_system/ready` and `/admin_live` require an ADMIN token. The settings page displays operational status.

The auxiliary `health.sh` calls `/api/healthy_system/live` and checks container state. Its HTTPS request still uses `-k`, which disables certificate verification. Use the command above for a TLS-verified liveness check.

## Interactive documentation

Swagger UI is available at `/api/docs` and `/docs`; ReDoc is at `/redoc`. Both use `/openapi.json`. The backend serves ReDoc through an explicit route with a pinned 2.5.1 bundle from jsDelivr.

If ReDoc is blank, inspect the browser's network requests and console. Confirm that `/redoc` returns its HTML, `/openapi.json` returns a valid schema, and `https://cdn.jsdelivr.net/npm/redoc@2.5.1/bundles/redoc.standalone.js` loads without browser/network blocking. Successful HTML delivery alone does not prove that the reference interface rendered. Compare Swagger and the public liveness endpoint to distinguish a documentation asset failure from a backend problem.

## Scheduled and manual backups

The backup container runs `/scripts/backup.sh` daily at 03:00 in `Europe/Madrid`, configured in the image through `/etc/localtime` and `/etc/timezone`. Compose does not pass `TZ` to this service; adding it only to `.env` does not change the schedule's timezone. A different timezone requires adjusting the image or explicitly supplying the container's timezone configuration. Do not duplicate the job in a host cron.

```bash
docker compose logs --tail=100 backup
docker compose exec -T backup cat /etc/crontabs/root
```

To trigger a backup in the selected environment:

```bash
sh deployment/scripts/backup.sh
```

This creates an archive and can apply retention. Archives in `../backups/` contain a plain PostgreSQL dump under `backups/<archive-base>.sql` and `/storage` contents, including any quarantine/temporary files present.

Scheduled backups and the manual command above are implemented. The backup-management controls visible in Settings call `/api/backups`, but that API is not registered in the current backend. Do not use those controls as the demonstration of backup creation, download, deletion or retention configuration. Web administration is separate from the subject's automated-backup and recovery requirement.

The dump uses `--no-owner --no-privileges`. It does not back up cluster roles, `litellm_db`, Vault or the private environment file. Protect the original APP_ENCRYPTION_KEY, LITELLM_SALT_KEY and matching configuration separately.

## Retention and archive verification

The internal BACKUPS_NBR default is three. Each successful run deletes one oldest archive if the count is above the limit; an existing surplus may require several runs. Environment changes affect this setting only if Compose passes it to the container.

Choose an existing filename, then inspect without restoring:

```bash
ls -lh ../backups/
gzip -t ../backups/EXISTING_BACKUP.tar.gz
tar -tzf ../backups/EXISTING_BACKUP.tar.gz
sha256sum ../backups/EXISTING_BACKUP.tar.gz
```

Replace EXISTING_BACKUP with the actual archive name. Check both SQL and storage members. Archive integrity alone does not prove a successful database/file recovery.

## Recovery environment

Use a separate machine/VM or a deliberately isolated deployment. A second clone alone is insufficient because Compose fixes container names and publishes ports 443/4000.

Prepare PostgreSQL, backup and Vault, the matching encryption key, and an archive containing an original with a known SHA-256. Place the archive in the recovery environment's `backups/` directory so it is also available in the backup container at `/backups` with the same name.

Before proceeding, `restore.sh` requires a readable `src/.env` and an `APP_ENCRYPTION_KEY` matching its expected URL-safe Base64 shape. Missing/unreadable configuration or a missing/malformed key stops the script before confirmation or data replacement. This check does not establish that the key is the installation's original key, matches Vault or can decrypt the archived documents. Preserve the original configuration and verify decryption after recovery.

The connection-closing query now connects to the application database and filters `pg_stat_activity` with `datname = current_database()`, excluding its own connection. It no longer compares against the literal `dbname`. This code correction does not itself constitute evidence of a successful restore.

## Restore and verify

From the recovery environment's `src/` directory:

```bash
sh deployment/scripts/restore.sh /ABSOLUTE/PATH/TO/EXISTING_BACKUP.tar.gz
```

The script asks for `RESTORE`, validates members/paths, stops the backend, replaces storage, recreates/imports the application database and restarts the backend. Use an absolute input path because the script changes its working directory.

Recovery is sequential across filesystem and database, not atomic. If it fails, retain logs and determine the completed phase before resuming.

Verify container state and readiness, sign in with a test account, consult known business records, preview/download a previous original and compare its SHA-256. Confirm relationships and permissions. Verify cron/retention separately; SQL restoration does not prove document decryption or AI-provider availability.
