# Multi-Tenant RAG & Workflow Integration Engine

Secure organizational knowledge retrieval, grounded AI answers with citations, and controlled workflow automation.

## Status
People can use the platform in the browser. The API verifies logins and manages organizations, members, roles, invitations, and an audit log. It accepts PDF and text files, which background workers split into chunks and embed. Members can search the documents and ask questions; every statement of an answer comes with an exact quote that the server has found in the document. Conversations are private to the person who started them. Each organization is isolated in the API and in the database. In the web app people sign in, upload and manage documents, ask questions and check the quotes, and invite and manage members. They can also report a problem: after someone else has approved the request, a worker creates an issue in a private GitHub repository. Owners and admins see what AI costs, and monthly budgets limit it. Everything can run on your own computer or on one server, with backups, updates, and monitoring; it has not been hosted for real users yet.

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

Create the remaining secrets. This writes random ones to `apps/web/.env.local` and, if they are missing, `WEB_CLIENT_SECRET` and `INTEGRATION_ENCRYPTION_KEY` to `.env`; it never overwrites anything:

```powershell
npm --prefix apps/web run setup
```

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

Sign in as a test user: `alice` or `bob`, or `carol`, whose email address is unverified. They exist only on your computer; the password is in `infra/keycloak/realm.json`. To see how an organization looks to someone else, invite `bob@example.test` and open the link in a private window.

Open the web app as `localhost`, not `127.0.0.1`: sign-in works only at the registered address. After `npm --prefix apps/web run build`, `npm --prefix apps/web run start` runs it as in production, which is noticeably faster.

Database passwords in `.env` apply only when the volume is first created.

### Call the API as a test user
The web app is not needed for this. Get a token, valid for a few minutes:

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

Ask a question about it. Add `conversation_id` from the response to the next request to ask a follow-up:

```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/v1/chat/query -Headers @{ Authorization = "Bearer $token"; "X-Tenant-ID" = $tenant } -ContentType "application/json" -Body '{"question":"Which web framework is used?"}' | ConvertTo-Json -Depth 8
```

### Send requests to GitHub
An organization starts without connections, so nothing can be sent. Under **Settings**, an owner or admin can add a practice connection, which only pretends to create tickets, or a real one:

1. In GitHub, choose a **private** repository with issues switched on. Public ones are refused.
2. Create a [fine-grained token](https://github.com/settings/personal-access-tokens/new) for this one repository, with the repository permission **Issues: Read and write**.
3. Enter the repository and the token under **Settings**, and choose the connection for the action "Report a problem".

Nobody can approve their own request. To try it alone, either invite a second test user, or as the only member switch approval off under **Settings**. Whether a token may also write shows only when the first request is sent.

Tokens are stored encrypted with `INTEGRATION_ENCRYPTION_KEY` from `.env`. If that key is lost or changed, every token must be entered again. If GitHub is not offered, the key is missing: run the setup command and then `docker compose up` again.

### Use real AI
By default local stand-ins replace the AI: search matches only shared words, and an "answer" is just the best matching sentence. For real ones, edit `.env` and repeat the `docker compose up` command:

- **Search by meaning:** `EMBEDDING_PROVIDER=openai` and `OPENAI_API_KEY`. All document text is sent to OpenAI. Reprocess existing documents afterwards: embeddings of different models cannot be compared.
- **Written answers:** `CHAT_PROVIDER=openai`, or `CHAT_PROVIDER=anthropic` with `ANTHROPIC_API_KEY` and `CHAT_MODEL`. Each question, the recent part of its conversation, and up to eight passages are sent to that company. When someone lets AI fill in a request form, their description is sent too.

You pay OpenAI and Anthropic for this. **Google Gemini is free** and can do both:

1. Create an API key in [Google AI Studio](https://aistudio.google.com). Leave billing off, so nothing can be charged.
2. Set `EMBEDDING_PROVIDER=gemini`, `CHAT_PROVIDER=gemini`, `CHAT_MODEL=` (empty), and `GEMINI_API_KEY` in `.env`.

On the free plan Google may use what is sent to improve its products, and people may read it: **never use private documents.** Google's terms also require an age of 18 and forbid the free plan for apps offered to users in the EEA, Switzerland, or the UK. It allows only a limited number of requests per minute and day, shown in AI Studio. When it is reached, questions fail with a message and large documents may not finish processing.

### Measure answer quality
With both providers set in `.env`, this asks 31 questions about a made-up company and grades the answers. With OpenAI or Anthropic it costs money, usually well under one dollar. With Gemini it is free but slower, because it asks one question at a time. From `services/api`:

```powershell
uv run pytest -s tests/evaluation/measure_answers.py
```

If Gemini's daily limit stops it, it prints how to continue the next day.

## Run on a server
[Operations](docs/OPERATIONS.md) explains what you need, the installation, updates, backups, and what to do when something fails.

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

With the containers running and the web app built, `npm run test:browser` uses it as a person would, in about five minutes. Windows' own Edge is used; elsewhere run `npx playwright install chromium` first. It leaves organizations with addresses starting with `browser-` in the local database.

## Layout
- `apps/web` — Next.js web app
- `services/api` — FastAPI API, Celery worker and scheduler, and migrations
- `infra/postgres` — database roles and extensions
- `infra/keycloak` — local login provider with test users
- `infra/production` — setup, backup, restore, and update of a server
- `docs` — specifications and decisions

## Documentation
- [System design](docs/SYSTEM_DESIGN.md)
- [Database design](docs/DATABASE_DESIGN.md)
- [API specification](docs/API_SPECIFICATION.md)
- [Security](docs/SECURITY.md)
- [Operations](docs/OPERATIONS.md)
- [Testing strategy](docs/TESTING_STRATEGY.md)
- [Architecture decisions](docs/DECISIONS.md)
