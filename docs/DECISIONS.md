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
**Status:** Accepted. Token verification implemented in Phase 2 and the browser sign-in flow in Phase 5 (see ADR-026). The API accepts any standards-compliant OIDC issuer; Keycloak is used locally. Users are identified by issuer and subject, not email. The web app keeps tokens in a server-side session with `httpOnly` cookies.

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
**Status:** Accepted, implemented in Phase 3. OpenAI `text-embedding-3-small` with 1,536 dimensions, behind an interface. Each chunk records its model, because vectors of different models cannot be compared. A local fake provider serves development and tests and is refused in production. ADR-021 covers searching them.

## ADR-020 — Permanent deletion
**Status:** Accepted, implemented in Phase 3. Deleting hides a document at once and then erases it; there is no archive or undo. The audit log keeps the document's ID but not its name.

## ADR-021 — Search without an index
**Status:** Accepted, implemented in Phase 4. Search combines meaning (vectors) and words (PostgreSQL full text, `simple` configuration, so it works the same in every language) and reads all passages of one organization. Measured with 50,000 passages: 0.6 seconds by meaning and 1.0 by words. A vector index would have to filter by tenant afterwards and could miss results. A GIN index would never be used, because PostgreSQL will not run `@@` before a row-level security check. Revisit if an organization grows well beyond that size.

## ADR-022 — Rare words count more
**Status:** Accepted, implemented in Phase 4. `ts_rank` ignores how common a word is, so filler words would win. Passages are ranked by the summed rarity of the question's words they contain, using at most its 16 longest words.

## ADR-023 — Chat providers
**Status:** Accepted, implemented in Phase 4. OpenAI and Anthropic behind one interface that asks for a fixed JSON structure and offers no tools. `gpt-6.1-terra` is the default for OpenAI; for Anthropic the model must be chosen. A failed provider is reported, never silently replaced by the other, because that would send data to a company nobody chose. A local fake serves development and is refused in production.

## ADR-024 — Only verified quotes
**Status:** Accepted, implemented in Phase 4. The server searches each quote in the passage it names, ignoring only differences in spacing and typographic quotes or dashes, and saves the document's own characters. One wrong quote rejects the whole answer, because leaving out a statement could change the meaning of the rest.

## ADR-025 — Conversations
**Status:** Accepted, implemented in Phase 4. Private to the creator, enforced by row-level security on both tenant and user. A question is saved together with its answer, so an outage leaves nothing half-finished. Citations point to the document and page, not the passage, because reprocessing replaces passages. They disappear with their document.

## ADR-026 — Sessions on the web server
**Status:** Accepted, implemented in Phase 5. The web server signs people in with `openid-client` and keeps their tokens encrypted in Redis; the browser gets only a random ID. A stolen script or browser extension therefore finds no token, and signing out works at once. If Redis is lost, everyone signs in again.

## ADR-027 — Rendering for each request
**Status:** Accepted, implemented in Phase 5. A strict content policy needs a new nonce for every page, which rules out prerendered and cached pages. Everything behind the sign-in is personal and changes often, so little would be gained by caching.

## ADR-028 — The API says what a role may do
**Status:** Accepted, implemented in Phase 5. Responses about an organization include the caller's permissions and manageable roles. The web app hides what is not allowed without a second copy of the role matrix.

## ADR-029 — Actions are code
**Status:** Accepted, implemented in Phase 6. An action is a form, a function that turns it into a ticket, and nothing else. Organizations choose only its connection and approval. A workflow builder would need far more protection and nobody has asked for one.

## ADR-030 — Look before sending again
**Status:** Accepted, implemented in Phase 6. GitHub offers no way to recognize a repeated request. The time of sending is saved first, each ticket carries the request's ID in a hidden comment, and an attempt that finds such a time waits a minute and looks for the ticket before creating one. If no answer can be had, the request is called `unclear` instead of guessing. This makes a second ticket very unlikely, not impossible.

## ADR-031 — GitHub Issues with a token for each repository
**Status:** Accepted, implemented in Phase 6. An organization enters a fine-grained token for one private repository. A GitHub App would avoid long-lived tokens but needs a public address for its setup, so it can be considered with hosting.

## ADR-032 — Encrypted tokens in the database
**Status:** Accepted, implemented in Phase 6. The key stays in the environment, so a copy of the database alone reveals no token. Changing the key makes stored tokens unreadable; they are entered again. On the server it is in the administrator's settings file (ADR-036).

## ADR-033 — AI fills in forms only
**Status:** Accepted, implemented in Phase 6. The AI has no tools, sees only the person's description, and returns a filled-in form that passes the same checks as any other. Because a person sends it and another approves it, a misleading text can at worst produce a bad draft.

## ADR-034 — Budgets in estimated dollars
**Status:** Accepted, implemented in Phase 7. Every AI call stores its estimated cost, computed from a price list in the code, so later price changes do not rewrite the past. Before a call, the month's sum is compared with the organization's budget and the platform's. Nothing is reserved in advance: that would need cleaning up after crashes, and the possible excess is a few calls. Only the operator sets budgets, with a command that uses the schema owner's database role, because there is no billing and organizations must not raise their own limit.

## ADR-035 — Metrics without traces
**Status:** Accepted, implemented in Phase 7. OpenTelemetry sends metrics to any compatible service, and nothing else. Traces would contain addresses with IDs, and error logs could quote documents; for one server, the logs on the server with their request IDs are enough. The API measures waiting jobs itself, so a stopped worker is noticed. Langfuse was dropped: it would store questions and answers a second time and needs more memory than the whole platform.

## ADR-036 — One server
**Status:** Accepted, implemented in Phase 7. Production runs with Docker Compose on one server, with its own login server and database. That is cheap and easy to understand, and one person can run it. The price is that a failure of the server interrupts everything until a restore, and that data can be up to 24 hours old. Secrets are in one file on the server: a secret manager would need a key on the same server. Several servers, managed databases, or cloud file storage need changes only in the setup and in the storage adapter.

## ADR-037 — Updates that can return
**Status:** Accepted, implemented in Phase 7. The administrator starts updates on the server; GitHub only publishes images, so a stolen GitHub account cannot install anything by itself. The update stops the app and copies the databases before it changes them. If the new version does not become healthy, the old version and that copy return, so migrations need no way back. The web app starts last, so no change by a user can be lost. The price is an interruption of one and a half to three minutes.

## ADR-038 — Backups with restic
**Status:** Accepted, implemented in Phase 7. Each night restic copies both databases and all files, encrypted, to S3-compatible storage at another company, and only what has changed. The host's own server snapshots are no substitute: they are lost together with the account. Continuous copies of the database would reduce the possible loss from a day to minutes, but need more care than one server justifies.

## ADR-039 — A free AI provider
**Status:** Accepted, implemented after Phase 7. Gemini's free plan does both jobs, embeddings (`gemini-embedding-2`, shortened to our 1,536 dimensions) and answers (`gemini-3.1-flash-lite`), so the platform can be tried with real AI at no cost. Groq's free plan offers no embeddings. A 3-billion-parameter model on a laptop without a graphics card needed two minutes for one short question and marked it as unanswerable although the answer was in the text. The adapter calls Google's `generateContent` directly over HTTP, which stores no conversation, needs no further library, and lets us wait exactly as long as Google asks when a limit is reached. The small model is the default because on the free plan it answered all 31 evaluation questions correctly, in 1.5 seconds each, while the larger `gemini-3.8-flash` needed from 20 seconds to over a minute for a trivial question. The price is privacy, so production needs explicit consent.
