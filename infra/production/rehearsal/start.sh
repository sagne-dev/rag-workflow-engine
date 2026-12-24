#!/usr/bin/env bash
# Starts the production setup on your own computer with invented settings. It cannot reach
# the AI service, so documents stay unsearchable. Usage: start.sh <version of the local images>
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
export REHEARSAL=1 MSYS_NO_PATHCONV=1
umask 077

if [[ ! -f ../.env ]]; then
  bash ../setup.sh
  sed -i \
    -e "s|^APP_DOMAIN=.*|APP_DOMAIN=app.rag.test|" -e "s|^LOGIN_DOMAIN=.*|LOGIN_DOMAIN=login.rag.test|" \
    -e "s|^SMTP_HOST=.*|SMTP_HOST=mail|" -e "s|^SMTP_PORT=.*|SMTP_PORT=1025|" \
    -e "s|^SMTP_FROM=.*|SMTP_FROM=login@rag.test|" -e "s|^SMTP_USER=.*|SMTP_USER=rehearsal|" \
    -e "s|^SMTP_PASSWORD=.*|SMTP_PASSWORD=rehearsal|" -e "s|^SMTP_STARTTLS=.*|SMTP_STARTTLS=false|" \
    -e "s|^OPENAI_API_KEY=.*|OPENAI_API_KEY=not-a-real-key|" \
    -e "s|^BACKUP_REPOSITORY=.*|BACKUP_REPOSITORY=s3:http://storage:7070/backups|" \
    -e "s|^BACKUP_REGION=.*|BACKUP_REGION=us-east-1|" \
    -e "s|^BACKUP_ACCESS_KEY_ID=.*|BACKUP_ACCESS_KEY_ID=rehearsal|" \
    -e "s|^BACKUP_SECRET_ACCESS_KEY=.*|BACKUP_SECRET_ACCESS_KEY=rehearsal-only|" \
    -e "s|^# --- Optional ---|&\nKEYCLOAK_ADMIN_PORT=8081|" \
    -e "s|^TOTAL_MONTHLY_BUDGET_USD=.*|TOTAL_MONTHLY_BUDGET_USD=1|" \
    -e "s|^DEFAULT_MONTHLY_BUDGET_USD=.*|DEFAULT_MONTHLY_BUDGET_USD=1|" ../.env
fi
sed -i "s|^VERSION=.*|VERSION=${1:?version}|" ../.env

if [[ ! -f .data/ca.crt ]]; then
  mkdir -p .data
  openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj "/CN=Rehearsal only" \
    -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -keyout .data/ca.key -out .data/ca.crt 2>/dev/null
fi
cat >.data/rehearsal.caddy <<'OPTIONS'
local_certs
skip_install_trust
pki {
	ca local {
		root {
			cert /etc/caddy/options/ca.crt
			key /etc/caddy/options/ca.key
		}
	}
}
OPTIONS
# The services do not run as you. Nothing outside the rehearsal trusts this authority.
chmod -R a+rX .data
bash ../compose.sh up --detach --wait
