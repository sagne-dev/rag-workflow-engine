#!/usr/bin/env bash
# Checks from outside what the rehearsal setup shows to the internet.
set -euo pipefail

status() { # expected status, address
  local got
  got=$(curl --silent --insecure --path-as-is --output /dev/null --write-out '%{http_code}' \
    --resolve app.rag.test:443:127.0.0.1 --resolve app.rag.test:80:127.0.0.1 \
    --resolve login.rag.test:443:127.0.0.1 "$2")
  if [[ $got != "$1" ]]; then
    echo "$2 answered $got instead of $1" >&2
    failed=1
  fi
}
failed=0
status 308 http://app.rag.test/
status 200 https://app.rag.test/
status 200 https://app.rag.test/api/health
status 200 https://login.rag.test/realms/rag/.well-known/openid-configuration
for path in "" admin/ admin/master/console/ admin/realms/rag/users realms/master metrics health \
  realms/rag/../master realms/rag/%2e%2e/master realms/rag/..%2fmaster; do
  status 404 "https://login.rag.test/$path"
done

# Only the web server and, for this computer, the login server's admin page may be open.
open=$(docker ps --filter label=com.docker.compose.project=rag-production \
  --format '{{.Label "com.docker.compose.service"}} {{.Ports}}' |
  grep -e '->' | grep -v -e '^mail ' -e '^caddy ' -e '^keycloak .*127.0.0.1:[0-9]*->8080/tcp' || true)
if [[ -n $open ]]; then
  echo "Unexpected open ports: $open" >&2
  failed=1
fi
[[ $failed == 0 ]] && echo "All checks passed."
exit "$failed"
