#!/usr/bin/env bash
# Replaces ALL data on this server with a backup.
# Usage: restore.sh list | restore.sh latest | restore.sh <ID from the list>
# shellcheck source=infra/production/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

snapshot=${1:?Usage: restore.sh list, latest, or an ID from the list}
if [[ $snapshot == list ]]; then
  restic snapshots --host production
  exit
fi
only_one_at_a_time
restic snapshots "$snapshot" --host production
read -rp "This replaces all data on this server. Type 'replace' to go on: " answer
[[ $answer == replace ]] || { echo "Nothing was changed."; exit 1; }
SECONDS=0

dc stop web worker scheduler api keycloak
dc up --detach --wait postgres redis
restic restore "$snapshot" --host production --target / --include /staging/nightly
# One level down, because the folder above the files is read-only and cannot be restored.
restic restore "$snapshot:/data" --host production --target /data --include /uploads --delete
load_databases nightly
in_staging "rm -rf /staging/nightly"
# Sign-ins and waiting messages belong to the replaced data. Jobs are in the database.
# shellcheck disable=SC2016 # The container fills in its own password.
dc exec -T redis sh -c 'REDISCLI_AUTH=$REDIS_PASSWORD redis-cli flushall' >/dev/null
dc up --detach --wait
echo "Restored in $SECONDS seconds. Everyone has to sign in again."
