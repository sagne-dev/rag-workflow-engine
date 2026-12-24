#!/usr/bin/env bash
# `docker compose` for the production setup, for example: compose.sh logs --tail 100 api
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
[[ -f infra/production/.env ]] || { echo "Run infra/production/setup.sh first." >&2; exit 1; }
files=(-f compose.production.yaml)
# Only for trying it out: see rehearsal/compose.yaml.
[[ -z ${REHEARSAL:-} ]] || files+=(-f infra/production/rehearsal/compose.yaml)
exec docker compose --project-directory . --env-file infra/production/.env "${files[@]}" "$@"
