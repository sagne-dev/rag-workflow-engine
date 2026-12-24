# shellcheck shell=bash
# Shared by backup.sh, restore.sh, and update.sh.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
umask 077
DATABASES=(rag_engine keycloak)

dc() { bash "$here/compose.sh" "$@"; }
restic() { dc run --rm -T backup "$@" </dev/null; }
in_staging() { dc run --rm -T --entrypoint sh backup -c "$1"; }

setting() { # name -> value without quotes
  sed -n "s/^$1=//p" "$here/.env" | tail -1 | sed "s/^'\(.*\)'\$/\1/"
}

only_one_at_a_time() {
  mkdir "$here/.lock" 2>/dev/null || {
    echo "Another backup, restore, or update is running. If not, delete $here/.lock" >&2
    exit 1
  }
  trap 'rmdir "$here/.lock"' EXIT
}

# The functions below stop at each `|| return`, because `set -e` does not apply inside
# functions that are called as part of a condition.

# Copies both databases to a private volume. Each copy is consistent in itself.
dump_databases() { # directory
  in_staging "rm -rf /staging/$1 && mkdir -p /staging/$1" || return
  local name
  for name in "${DATABASES[@]}"; do
    # Uncompressed, so that nightly backups only add what has changed.
    dc exec -T postgres pg_dump --username postgres --format custom --compress 0 "$name" |
      in_staging "cat > /staging/$1/$name.dump" || return
  done
}

# Replaces both databases. Everything that uses them must be stopped.
load_databases() { # directory
  local name
  for name in "${DATABASES[@]}"; do
    dc exec -T postgres dropdb --username postgres --force --if-exists "$name" || return
    dc exec -T postgres createdb --username postgres "$name" || return
    if [[ $name == rag_engine ]]; then
      dc exec -T postgres psql -qv ON_ERROR_STOP=1 --username postgres --dbname "$name" \
        --file /docker-entrypoint-initdb.d/02-database.sql || return
    else
      dc exec -T postgres psql -qv ON_ERROR_STOP=1 --username postgres --command \
        "ALTER DATABASE keycloak OWNER TO keycloak; REVOKE ALL ON DATABASE keycloak FROM PUBLIC" || return
    fi
    in_staging "cat /staging/$1/$name.dump" |
      dc exec -T postgres pg_restore --username postgres --dbname "$name" --single-transaction || return
  done
}
