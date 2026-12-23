# Multi-Tenant RAG & Workflow Integration Engine

Secure organizational knowledge retrieval, grounded AI answers with citations, and controlled workflow automation.

## Status
Phases 1 to 3 are complete. The API verifies logins and manages organizations, members, roles, invitations, and an audit log. It accepts PDF and text files, which background workers split into chunks and embed. Each organization is isolated in the API and in the database. Documents cannot be searched or asked about yet (Phase 4), the web app is still a shell without a sign-in page (Phase 5), and there are no workflows (Phase 6).

## Requirements
- Docker Desktop (with WSL 2 on Windows)
- Node.js 24.15 or later
- [uv](https://docs.astral.sh/uv/) for running backend checks

Keep the repository outside OneDrive or other synced folders.

## Run locally
From the repository root in PowerShell:

```powershell
Copy-Item .env.example .env
```

If you already have a `.env`, add the `AUTH_*` and `KEYCLOAK_*` lines from `.env.example` to it instead.

```powershell
docker compose up --build --detach --wait postgres redis keycloak api worker scheduler
```

Then start the web app:

```powershell
npm --prefix apps/web ci
```

```powershell
npm --prefix apps/web run dev
```

- Web: http://localhost:3000
- API docs: http://localhost:8000/docs
- Readiness: http://localhost:8000/api/v1/health/ready

Database passwords in `.env` apply only when the volume is first created.

### Call the API as a test user
The local Keycloak has three test users: `alice` and `bob`, and `carol`, whose email is unverified. They exist only on your computer; the password is in `infra/keycloak/realm.json`. Get a token, valid for a few minutes:

```powershell
$token = (Invoke-RestMethod -Method Post http://127.0.0.1:8080/realms/rag-local/protocol/openid-connect/token -Body @{ client_id = "rag-dev-cli"; grant_type = "password"; scope = "openid"; username = "alice"; password = (Read-Host "Password") }).access_token
```

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/auth/me -Headers @{ Authorization = "Bearer $token" }
```

Create an organization, then upload a file to it (this needs `curl.exe`, included in Windows):

```powershell
$tenant = (Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/v1/tenants -Headers @{ Authorization = "Bearer $token" } -ContentType "application/json" -Body '{"name":"Acme","slug":"acme"}').id
```

```powershell
curl.exe -H "Authorization: Bearer $token" -H "X-Tenant-ID: $tenant" -F "file=@README.md" http://127.0.0.1:8000/api/v1/documents
```

The document's `status` becomes `indexed` or `failed` within moments:

```powershell
curl.exe -H "Authorization: Bearer $token" -H "X-Tenant-ID: $tenant" http://127.0.0.1:8000/api/v1/documents
```

### Use real embeddings
By default a local stand-in creates embeddings that match only shared words. To use OpenAI, set `EMBEDDING_PROVIDER=openai` and `OPENAI_API_KEY` in `.env` and repeat the `docker compose up` command. Document text is then sent to OpenAI, and you pay for it. Reprocess existing documents afterwards: embeddings of different models cannot be compared.

## Checks
Backend, from `services/api`:

```powershell
uv run ruff format --check .
```

```powershell
uv run ruff check .
```

```powershell
uv run mypy
```

```powershell
uv run pytest -m "not integration"
```

With the containers running (tests use a separate, disposable database):

```powershell
uv run pytest -m integration
```

Web, from `apps/web`: `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`.

## Layout
- `apps/web` — Next.js web app
- `services/api` — FastAPI API, Celery worker and scheduler, and migrations
- `infra/postgres` — database roles and extensions
- `infra/keycloak` — local login provider with test users
- `docs` — specifications and decisions

## Documentation
- [System design](docs/SYSTEM_DESIGN.md)
- [Database design](docs/DATABASE_DESIGN.md)
- [API specification](docs/API_SPECIFICATION.md)
- [Security](docs/SECURITY.md)
- [Testing strategy](docs/TESTING_STRATEGY.md)
- [Architecture decisions](docs/DECISIONS.md)
