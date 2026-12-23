# Development Roadmap

## Phase 0 — Repository audit
Inspect files, Git status, stack, conventions, existing work, risks, and propose a plan. No destructive edits.

## Phase 1 — Foundation
Create/verify Next.js and FastAPI structure, config validation, `.env.example`, Docker Compose, PostgreSQL/pgvector, Redis, Alembic, health checks, and CI. Verify local startup.

## Phase 2 — Identity and tenancy
Implement users, tenants, memberships, roles, tenant resolution, authorization, RLS, audit events, and cross-tenant negative tests. Do not proceed until isolation tests pass. Browser sign-in is part of Phase 5.

## Phase 3 — Document ingestion
Implement private storage, upload validation, document lifecycle, PDF/text extraction, normalization, chunking, content hashing, Celery jobs, embeddings, pgvector storage, embedding usage capture, and upload rate limits. Test idempotency and retries.

## Phase 4 — RAG
Implement full-text search, vector search, RRF, permission filters, LLM adapters, grounded answer generation, citation validation, insufficient-evidence behavior, chat usage capture, and chat rate limits. Add evaluation tests.

## Phase 5 — Frontend
Implement sign-in, workspace, documents, upload progress, chat, citations, conversation history, members/settings, responsive and accessible states. Connect to real APIs.

## Phase 6 — Workflow engine
Implement workflow registry, schemas, permissions, approval state machine, idempotency, audit events, mock adapter, then one real integration.

## Phase 7 — Production hardening
Add cost reporting, quotas, tracing, metrics, Langfuse if configured, golden Q&A evaluation, backup/restore docs, deployment, and runbooks.

## Definition of done
Each feature has acceptance criteria, typed validation, authorization, tests for success/failure/security, updated documentation, and verified lint/type/test results. Report skipped tests separately. Keep the app runnable after each phase.
