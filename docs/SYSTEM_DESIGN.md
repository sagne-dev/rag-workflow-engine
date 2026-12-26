# System Design

## Architecture choice
Use a modular monolith initially. Deploy web, API, and worker as separate processes, while keeping one well-structured backend codebase. Do not split into microservices without measured need.

## Context diagram
```mermaid
flowchart TB
 U[Organization users] --> W[Next.js web app]
 W --> A[FastAPI API]
 A --> I[Identity and tenant authorization]
 A --> R[RAG orchestration]
 R --> S[Hybrid retrieval]
 S --> DB[(PostgreSQL + pgvector)]
 R --> L[LLM provider adapters]
 A --> Q[Redis queue]
 Q --> C[Celery workers]
 C --> F[Private file storage]
 C --> DB
 A --> WF[Workflow engine]
 WF --> Q
 C --> X[GitHub Issues]
 A --> O[Logs, metrics, traces, audit]
```

## Components
- Web: sign-in and sessions, organizations, documents, chat with citations, requests, members, usage, settings.
- API: authentication, tenant membership, validation, authorization, orchestration.
- Identity: users, tenants, memberships, roles, invitations.
- Documents: upload, metadata, lifecycle, storage references.
- Ingestion: extraction, normalization, chunking, hashing, embedding.
- Retrieval: vector search, full-text search, RRF, permission filtering.
- Chat: conversation, answer generation, citation validation.
- LLM adapters: provider interface, timeout, retry, fallback, usage capture.
- Workflows: actions defined in code, requests, approval, execution, AI form filling.
- Integrations: connections, encrypted tokens, and one adapter for each ticket system.
- Usage: recording and estimating the cost of AI calls, budgets, reports.
- Workers: long-running ingestion and workflow tasks.
- Observability: request IDs, logs, metrics, audit.

## Web requests
1. The browser talks only to the web server and identifies itself with a session cookie.
2. The web server finds the session in Redis, renews the access token if needed, and calls the API with it. One request at a time renews it, so parallel requests do not use a refresh token twice.
3. Pages are rendered on the server with current data. Changes are server actions, after which the page shows the new state.
4. Uploads and questions use route handlers under `/api` instead: uploads need progress and may exceed the limits of actions, and a question can take a minute, during which other actions would have to wait.

## Document flow
1. Check login, membership, role, and rate limits.
2. Receive the file, checking its size and content.
3. Store it privately and save the document and its job in one transaction. Answer `202`.
4. Notify the workers through Redis. If that fails, the scheduler resends every due job each 15 seconds.
5. A worker claims the job for ten minutes. Duplicate messages find nothing to claim.
6. Extract, clean, and split the text into chunks of about 2,000 characters that never cross a page.
7. Embed the chunks, reusing embeddings of unchanged text, and record usage.
8. Replace all chunks and mark the document `indexed` in one transaction, but only if the claim is still valid.

Temporary failures are retried up to five times with growing delays; unreadable files fail at once. Deletion follows the same path and is retried until it succeeds.

## RAG flow
1. Check login, membership, conversation ownership, and limits.
2. For a follow-up, ask the AI to rewrite the question so that it stands alone, using the last three exchanges.
3. Embed the question.
4. Rank the organization's passages by meaning and by words, 40 each, and combine both rankings with RRF: `score(d) = sum(1 / (60 + rank_i(d)))`.
5. Send the best eight to the AI, labelled `S1` to `S8`, as untrusted reference material.
6. The AI replies in a fixed structure: statements, each with labels and exact quotes.
7. Check that every label was sent and every quote occurs in its passage. If not, ask once more, then give up.
8. Check membership again and save question, answer, quotes, and usage in one transaction.

No database connection is held while waiting for the AI. If no passage is found, the AI is not asked.

## Workflow flow
An action is code with a strict form; so far there is one, "Report a problem". An organization only chooses which connection it uses and who approves.

1. Check login, membership, role, limits, and the form. The same key returns the earlier request.
2. Save the request with the exact text and destination, neither of which can change afterwards.
3. Wait up to seven days for someone else to approve or reject it.
4. A worker claims the job, as for documents.
5. Wait for the connection's turn: one ticket per second, longer if GitHub asks for it.
6. Check again that the person asking is still allowed to and that the destination is unchanged. Save the time of sending.
7. Create the ticket, which carries the request's ID in a hidden comment, and save its address.

```mermaid
stateDiagram-v2
 [*] --> waiting
 [*] --> queued: no approval needed
 waiting --> queued: approved
 waiting --> rejected
 waiting --> cancelled
 waiting --> expired
 queued --> running
 running --> queued: try again
 running --> succeeded
 running --> failed
 running --> unclear
 unclear --> queued: check again
```

GitHub does not recognize repeated requests. So if the answer to step 7 is lost, the next attempt comes at least a minute later and first looks for a ticket with that ID. After six attempts without an answer, a request that may have been sent becomes `unclear`: the app says so, and an owner or admin can let it look again. A second ticket remains possible if GitHub shows the first one very late.

People can let AI fill in the form from their own words. The AI sees only that text, and the result goes back to the person, who checks and sends it. AI cannot make, approve, or send a request.

## Repository structure
```text
repo/
├── apps/
│   └── web/
│       ├── src/app/
│       ├── src/components/{ui,layout}/
│       ├── src/features/{auth,organizations,invitations,members,documents,chat,workflows,integrations}/
│       ├── src/lib/{api-client,auth}/
│       └── tests/{lib,features,browser}/
├── services/
│   └── api/
│       ├── app/
│       │   ├── main.py
│       │   ├── core/
│       │   ├── api/v1/endpoints/
│       │   ├── modules/{identity,tenants,documents,ingestion,retrieval,chat,llm,workflows,integrations,usage,audit}/
│       │   ├── infrastructure/{auth,crypto,database,integrations,providers,queue,storage}/
│       │   └── workers/
│       ├── migrations/
│       ├── tests/{unit,integration,security}/
│       └── pyproject.toml
├── docs/
├── infra/
├── .github/workflows/
├── compose.yaml
├── .env.example
├── LICENSE
└── README.md
```

Within a backend module, use only the files that are needed:
```text
module/
├── models.py
├── schemas.py
├── repository.py
├── service.py
├── dependencies.py
├── exceptions.py
└── tests/
```
Route handlers stay thin. Services hold use cases. Repositories handle persistence. Provider adapters isolate vendors.

## Deployment
Local: web, API, Celery worker and scheduler, PostgreSQL/pgvector, Redis. 

Production: the same parts on one server, defined in `compose.production.yaml`:

```mermaid
flowchart LR
 Browser -->|HTTPS| Caddy
 Caddy --> Web
 Caddy --> Login[Login server]
 Web --> API
 Web --> Redis
 API --> Redis
 API --> DB[(PostgreSQL)]
 API --> Files[(Uploads)]
 Worker --> Redis
 Worker --> DB
 Worker --> Files
 Scheduler --> Redis
 Login --> DB
 DB -.->|nightly, encrypted| Backup[(Storage elsewhere)]
 Files -.-> Backup
```

The login server has its own database and role in the same PostgreSQL. Versions are published as images by GitHub and installed with `infra/production/update.sh`. If the server fails, the platform is down until it is restored elsewhere, and up to 24 hours of changes are lost. [Operations](OPERATIONS.md) describes installing, updating, and restoring.

## Reliability
Use timeouts, bounded retries, exponential backoff with jitter, idempotent jobs, queue monitoring, file/context limits, and measured indexes. Cache keys must include tenant and authorization/source-version context. Do not retry non-idempotent external actions unless provider idempotency or reconciliation exists.
