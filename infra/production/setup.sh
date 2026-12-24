#!/usr/bin/env bash
# Creates infra/production/.env with random secrets. Never changes a value that is set.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
umask 077

[[ -f .env ]] || cp settings.example .env
chmod 600 .env

fill() { # name, value: only if it is still empty
  if grep -q "^$1=\$" .env; then
    # `|` cannot occur in hex or base64.
    sed -i "s|^$1=\$|$1=$2|" .env
  fi
}
for name in POSTGRES_PASSWORD APP_OWNER_PASSWORD APP_USER_PASSWORD KEYCLOAK_DB_PASSWORD \
  KEYCLOAK_ADMIN_PASSWORD REDIS_PASSWORD WEB_CLIENT_SECRET BACKUP_PASSWORD; do
  fill "$name" "$(openssl rand -hex 32)"
done
for name in SESSION_ENCRYPTION_KEY INTEGRATION_ENCRYPTION_KEY; do
  fill "$name" "$(openssl rand -base64 32)"
done
# The version of the files in this folder.
fill VERSION "$(git describe --tags --exact-match 2>/dev/null || true)"
echo "Secrets are in infra/production/.env. Now fill in the settings at its top."
