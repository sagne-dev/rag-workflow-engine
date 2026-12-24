#!/usr/bin/env bash
# Copies databases and files, encrypted, to the backup storage and removes copies older
# than 30 days. Run it every night; docs/OPERATIONS.md shows how.
# shellcheck source=infra/production/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

[[ -n ${LOCK_HELD:-} ]] || only_one_at_a_time
[[ -n $(setting BACKUP_REPOSITORY) ]] || { echo "BACKUP_REPOSITORY is not set." >&2; exit 1; }

code=0
restic cat config >/dev/null || code=$?
if [[ $code == 10 ]]; then # Only this means that the storage is still empty.
  restic init
elif [[ $code != 0 ]]; then
  exit "$code"
fi

# Databases first: a file added in between is harmless, a missing one is not.
dump_databases nightly
restic backup --host production --tag "$(setting VERSION)" /staging/nightly /data/uploads
in_staging "rm -rf /staging/nightly"
restic forget --host production --group-by host --keep-within 30d --prune
restic check

ping=$(setting BACKUP_PING_URL)
if [[ -n $ping ]]; then
  # The address is a secret, so it is not shown when this fails.
  curl --fail --silent --max-time 10 --retry 3 --output /dev/null --config - <<<"url = \"$ping\"" ||
    echo "The backup worked, but the monitoring service was not told." >&2
fi
echo "Backup finished."
