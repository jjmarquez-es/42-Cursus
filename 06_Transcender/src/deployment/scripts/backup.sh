#!/bin/sh

# Manual backup trigger. The scheduled job runs inside the backup container.

set -eu

cd "$(dirname "$0")/../.."

docker compose exec backup /scripts/backup.sh