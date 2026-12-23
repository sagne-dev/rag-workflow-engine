# Architecture Decision Records

## ADR-001 — Modular monolith
**Status:** Accepted. Use one FastAPI codebase with explicit modules. This reduces early operational complexity. Extract services only when measured scale or team boundaries justify it.

## ADR-002 — PostgreSQL + pgvector
**Status:** Accepted. Use PostgreSQL as source of truth for relational data, full-text search, and vectors. Benchmark before adding a separate vector database.

## ADR-003 — AI provider adapters
**Status:** Accepted. Define chat and embedding interfaces to reduce vendor coupling. Configure model and vector dimensions explicitly.

## ADR-004 — Redis + Celery
**Status:** Accepted, implemented in Phase 3 (see ADR-017). Use workers for ingestion and long-running jobs. Ensure idempotency, retries, and queue monitoring.

## ADR-005 — Defense-in-depth tenant isolation
**Status:** Accepted. Enforce membership in the API and RLS in PostgreSQL. Use transaction-local tenant context and test with the runtime DB role.


## ADR-006 — Phase 0 product defaults
**Status:** Accepted (2026-12-22). Every tenant member can see all tenant documents in the MVP. Conversations are private to their creator. Requesters cannot approve their own sensitive workflow runs. Chat does not stream at first, so citations are validated before display.

## ADR-007 — Standard OIDC login
**Status:** Accepted. Token verification implemented in Phase 2; the browser sign-in flow is planned for Phase 5. The API accepts any standards-compliant OIDC issuer; Keycloak is used locally. Users are identified by issuer and subject, not email. The web app keeps tokens in a server-side session with `httpOnly` cookies.

## ADR-008 — Tenant selection
**Status:** Accepted. Implemented in Phase 2 for tenant IDs in the URL and in Phase 3 for the header, used by routes without one. `X-Tenant-ID` selects a tenant but grants nothing: membership is checked on every request before the transaction-local tenant context is set.

## ADR-009 — Separate database roles
**Status:** Accepted, implemented in Phase 1. `app_owner` owns the schema and runs migrations. `app_user` serves the API and worker, owns nothing, and cannot bypass RLS. Each migration grants `app_user` only the table privileges it needs.

## ADR-010 — Synchronous SQLAlchemy
**Status:** Accepted, implemented in Phase 1. The API and Celery share one synchronous persistence layer with FastAPI's thread pool. This avoids duplicate repositories and psycopg's async event-loop limitation on Windows. Do not hold a database connection open during AI provider calls.

## ADR-011 — Tooling
**Status:** Accepted, implemented in Phase 1. `uv` for Python and `npm` for the web app, both with committed lockfiles. Backend tests live in `services/api/tests`. LLM interfaces belong in `modules/llm`; vendor implementations belong in `infrastructure/providers`.

## ADR-012 — Earlier safety controls
**Status:** Accepted. Audit events move to Phase 2, usage capture to Phases 3 and 4, and rate limits to the phase that adds each costly endpoint. Phase 7 keeps quotas, telemetry, and dashboards.

## ADR-013 — One transaction per request
**Status:** Accepted, implemented in Phase 2. Identity, tenant context, the change, and its audit event share one transaction, committed before the response is sent. Any error undoes all of it.

## ADR-014 — Membership changes are serialized
**Status:** Accepted, implemented in Phase 2. Role changes, removals, and invitations lock the organization's row and then re-read the caller's role. Without this, two owners could leave at the same moment, or someone just demoted could still act.

## ADR-015 — Invitations
**Status:** Accepted, implemented in Phase 2. Accepting needs a single-use token and a login whose provider verified the invited address, so a leaked token is not enough. Tokens last seven days and are stored only as SHA-256 hashes. No email service exists yet: the inviter passes on the token.

## ADR-016 — Audit scope
**Status:** Accepted, implemented in Phase 2. Audit events record completed changes and are append-only for the application. Refused requests go to the application log instead, so that outsiders cannot write to an organization's audit log.

## ADR-017 — PostgreSQL holds the jobs
**Status:** Accepted, implemented in Phase 3. A job is saved in the same transaction as its document; Redis messages are only hints and may be lost or repeated. A run may save its result only while its claim is current, so crashed, slow, or duplicate runs cannot corrupt a document.

## ADR-018 — PDF parsing in a separate process
**Status:** Accepted, implemented in Phase 3. `pypdf` runs in a short-lived process with limits and an empty environment, so a hostile PDF cannot exhaust a worker or read its secrets from the environment. Stronger isolation, such as a container without network access, is left for production hardening.

## ADR-019 — Embeddings
**Status:** Accepted, implemented in Phase 3. OpenAI `text-embedding-3-small` with 1,536 dimensions, behind an interface. Each chunk records its model, because vectors of different models cannot be compared. A local fake provider serves development and tests and is refused in production. The search index is chosen in Phase 4, with real queries to measure.

## ADR-020 — Permanent deletion
**Status:** Accepted, implemented in Phase 3. Deleting hides a document at once and then erases it; there is no archive or undo. The audit log keeps the document's ID but not its name.
