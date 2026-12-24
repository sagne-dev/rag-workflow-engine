#!/usr/bin/env bash
# Backs up, installs a version, and checks it. If the new version does not work, the
# previous one returns with its data. Usage: update.sh v1.2.0
# shellcheck source=infra/production/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

use() { # version, commit
  # Readable for the services, which do not run as root.
  (umask 022 && git checkout --quiet --detach "$2")
  sed -i "s|^VERSION=.*|VERSION=$1|" "$here/.env"
}

# The web app comes last: until it works, nobody can change anything that a return to the
# previous version would lose.
start() {
  dc up --detach --wait postgres redis keycloak &&
    dc up --detach --wait api worker scheduler &&
    dc up --detach --wait
}

previous_data() {
  dc up --detach --wait postgres && load_databases before-update
}

go_back() { # "with data" if the new version may have changed the databases
  echo "Version $version does not work. Returning to $previous." >&2
  dc logs --tail 40 migrate keycloak api worker web >&2 || true
  dc stop web worker scheduler api keycloak || true
  use "$previous" "$previous_commit"
  if { [[ ${1:-} != "with data" ]] || previous_data; } && start; then
    echo "Version $previous is running again." >&2
  else
    echo "Version $previous could not return. See \"Restore\" in docs/OPERATIONS.md." >&2
  fi
  exit 1
}

# In a function, because git replaces this file while it runs.
main() {
  version=${1:?Usage: update.sh <version>}
  cd "$here/../.."
  only_one_at_a_time
  [[ -z $(git status --porcelain --untracked-files=no) ]] || {
    echo "Files of the project were changed on this server. Undo that first." >&2
    exit 1
  }
  git fetch --quiet --tags origin
  local commit
  commit=$(git rev-parse --verify --quiet "refs/tags/$version^{commit}") || {
    echo "There is no version $version." >&2
    exit 1
  }
  previous=$(setting VERSION)
  previous_commit=$(git rev-parse HEAD)

  LOCK_HELD=1 bash "$here/backup.sh"

  use "$version" "$commit"
  # Checks the settings and downloads everything while the old version still runs.
  if ! dc pull --quiet --policy missing; then
    use "$previous" "$previous_commit"
    echo "Version $version could not be prepared. Nothing was changed." >&2
    exit 1
  fi

  SECONDS=0
  dc stop web worker scheduler api keycloak || go_back
  dump_databases before-update || go_back
  start || go_back "with data"
  in_staging "rm -rf /staging/before-update"
  echo "Version $version is running. The interruption took $SECONDS seconds."
}
main "$@"
exit
