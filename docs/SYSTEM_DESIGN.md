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
 WF --> X[Allowlisted integration adapters]
 A --> O[Logs, metrics, traces, audit]
```

## Components
- Web: workspace switcher, document library, chat, citations, workflow UI, members, usage.
- API: authentication, tenant membership, validation, authorization, orchestration.
- Identity: users, tenants, memberships, roles, invitations.
- Documents: upload, metadata, lifecycle, storage references.
- Ingestion: extraction, normalization, chunking, hashing, embedding.
- Retrieval: vector search, full-text search, RRF, permission filtering.
- Chat: conversation, answer generation, citation validation.
- LLM adapters: provider interface, timeout, retry, fallback, usage capture.
- Workflow engine: allowlisted workflow registry, approval, execution, idempotency.
- Integrations: specific external provider adapters.
- Workers: long-running ingestion and workflow tasks.
- Observability: request IDs, logs, traces, metrics, audit.

## Document flow
1. Authenticate and authorize upload.
2. Validate file size, type, signature, and tenant.
3. Store file privately.
4. Create document record and queue job.
5. Worker extracts and normalizes text.
6. Hash content and skip unchanged content.
7. Split into chunks with page/section metadata.
8. Generate embeddings and persist tenant-owned chunks.
9. Update ingestion status and emit telemetry.

## RAG flow
1. Authenticate and resolve tenant membership.
2. Verify conversation access.
3. Embed query.
4. Run tenant-filtered vector search and full-text search.
5. Combine results with RRF.
6. Apply permissions before model context is assembled.
7. Mark retrieved text as untrusted reference material.
8. Generate answer and source chunk IDs.
9. Validate citations against retrieved chunk IDs.
10. Persist response and usage.

RRF example: `score(d) = sum(1 / (k + rank_i(d)))`. Tune `k` using evaluation data.

## Workflow flow
Intent or UI selection -> allowlisted workflow -> typed schema validation -> authorization -> approval if required -> provider adapter -> idempotency and audit -> result.

The model can suggest an action but cannot authorize it.

## Repository structure
```text
repo/
├── apps/
│   └── web/
│       ├── src/app/
│       ├── src/components/{ui,layout,features}/
│       ├── src/features/{auth,documents,chat,workflows,members,usage}/
│       ├── src/lib/{api-client,auth,utils}/
│       ├── src/hooks/
│       └── tests/
├── services/
│   └── api/
│       ├── app/
│       │   ├── main.py
│       │   ├── core/
│       │   ├── api/v1/endpoints/
│       │   ├── modules/{identity,tenants,documents,ingestion,retrieval,chat,llm,workflows,integrations,usage,audit}/
│       │   ├── infrastructure/{database,storage,queue,providers,telemetry}/
│       │   └── workers/
│       ├── migrations/
│       ├── tests/{unit,integration,security}/
│       └── pyproject.toml
├── docs/
├── infra/
├── .github/workflows/
├── compose.yaml
├── .env.example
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
Local: web, API, Celery worker, PostgreSQL/pgvector, Redis. Production: separately deploy web/API/worker, managed PostgreSQL, Redis, private object storage, secret manager, telemetry backend.

## Reliability
Use timeouts, bounded retries, exponential backoff with jitter, idempotent jobs, queue monitoring, file/context limits, and measured indexes. Cache keys must include tenant and authorization/source-version context. Do not retry non-idempotent external actions unless provider idempotency or reconciliation exists.
