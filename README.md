# Multi-Tenant RAG & Workflow Integration Engine

Secure organizational knowledge retrieval, grounded AI answers with citations, and controlled workflow automation.

## Status
Phase 1 (foundation) is in progress: the code is written, but the container stack has not been verified yet. There is no sign-in, document handling, AI, or workflow feature yet. See the [roadmap](docs/DEVELOPMENT_ROADMAP.md).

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

```powershell
docker compose up --build --detach --wait postgres redis api worker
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

With the containers running:

```powershell
uv run pytest -m integration
```

Web, from `apps/web`: `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`.

## Layout
- `apps/web` — Next.js web app
- `services/api` — FastAPI API, Celery worker, and migrations
- `infra/postgres` — database roles and extensions
- `docs` — specifications and decisions

## Documentation
- [Master build prompt](MASTER_PROMPT.md)
- [PRD](docs/PRD.md)
- [System design](docs/SYSTEM_DESIGN.md)
- [Database design](docs/DATABASE_DESIGN.md)
- [API specification](docs/API_SPECIFICATION.md)
- [Security](docs/SECURITY.md)
- [Development roadmap](docs/DEVELOPMENT_ROADMAP.md)
- [Testing strategy](docs/TESTING_STRATEGY.md)
- [Architecture decisions](docs/DECISIONS.md)
