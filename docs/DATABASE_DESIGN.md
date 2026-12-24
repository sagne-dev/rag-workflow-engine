# Database Design

Use PostgreSQL, pgvector, SQLAlchemy 2.x, and Alembic. PostgreSQL is the source of truth.

## Tables

### users
`id UUID PK`, `issuer`, `subject`, `email`, `display_name`, `created_at`, `updated_at`; unique `(issuer, subject)`. Email is not unique and never identifies a user.

### tenants
`id UUID PK`, `name`, `slug UNIQUE`, `status`, `created_at`, `updated_at`.

### memberships
`id UUID PK`, `tenant_id FK`, `user_id FK`, `role`, `status`, `created_at`; unique `(tenant_id, user_id)`. Initial roles: owner, admin, member, viewer.

### invitations
`id UUID PK`, `tenant_id FK`, `email`, `role`, `token_hash`, `expires_at`, `accepted_at`, `revoked_at`, `created_by`, `created_at`. Store token hashes, not raw invitation tokens. At most one open invitation per tenant and email.

### documents
`id UUID PK`, `tenant_id FK`, `uploaded_by FK`, `filename`, `media_type`, `size_bytes`, `content_sha256`, `status`, `error_code`, `page_count`, `created_at`, `updated_at`, `indexed_at`. Status: queued, processing, indexed, failed, deleting. Content is unique per tenant, ignoring documents being deleted. The storage key is derived from the tenant and document IDs.

### document_chunks
`id UUID PK`, `tenant_id FK`, `document_id`, `chunk_index`, `page_number`, `content`, `content_hash`, `embedding VECTOR(1536)`, `embedding_model`, `search_vector TSVECTOR` (generated from the content), `created_at`. A composite foreign key ensures that a chunk's tenant matches its document's. There is no search index on purpose (ADR-021).

### ingestion_jobs
`document_id PK`, `tenant_id FK`, `kind` (index, delete), `attempts`, `claim_id`, `available_at`. A row exists while work remains, at most one per document. It holds only IDs and times, because the dispatcher can read it for every tenant.

### conversations
`id UUID PK`, `tenant_id FK`, `user_id FK`, `title` (start of the first question), `created_at`, `updated_at` (last question). The runtime role can change only `updated_at`.

### messages
`id UUID PK`, `tenant_id FK`, `conversation_id FK`, `position`, `role` (user, assistant), `outcome` (answered, not_found, unverified; answers only), `parts JSONB`, `created_at`; unique `(conversation_id, position)`. Each part holds a `text` and the number of `citations` saved with it. The runtime role can only read and insert. Costs are in `usage_records`.

### message_citations
`message_id FK`, `position`, `tenant_id FK`, `part_index`, `document_id FK`, `page_number`, `quote`; primary key `(message_id, position)`. Composite foreign keys keep a citation within one tenant. Erasing a document erases its citations; a part with fewer rows than its saved number has lost a source. The runtime role can only read and insert.

### integrations
`id UUID PK`, `tenant_id FK`, `provider` (github, fake), `target` (such as `owner/repository`), `encrypted_token`, `next_send_at` (spaces out requests), `created_by FK`, `created_at`, `updated_at`; unique `(tenant_id, provider, target)`. The runtime role cannot change `provider` or `target`. Tokens are encrypted by the application; the key is not in the database.

### workflow_settings
`id UUID PK`, `tenant_id FK`, `action`, `integration_id FK` (empty: the action is off), `approval_required`, `admins_can_approve`, `created_at`, `updated_at`; unique `(tenant_id, action)`. The actions themselves are code, not data.

### workflow_runs
`id UUID PK`, `tenant_id FK`, `action`, `requested_by FK`, `idempotency_key`, `input JSONB`, `ticket JSONB` (exactly what is sent), `integration_id FK`, `provider`, `destination`, `approval_required`, `status`, `error_code`, `decided_by FK`, `decided_at`, `sent_at` (saved before sending), `finished_at`, `external_id`, `external_url`, `expires_at`, `created_at`, `updated_at`; unique `(tenant_id, requested_by, idempotency_key)`. Status: waiting, queued, running, succeeded, failed, unclear, rejected, cancelled, expired.

Constraints refuse a request decided by the person who made it, and one that runs without the approval it needs. The runtime role cannot change what was requested, by whom, or for where, and cannot delete a request.

### workflow_jobs
`run_id PK`, `tenant_id FK`, `attempts`, `claim_id`, `available_at`. As `ingestion_jobs`: a row exists while work remains, including the expiry of a waiting request, and holds only IDs and times.

### usage_records
`id UUID PK`, `tenant_id FK`, `user_id`, `operation`, `provider`, `model`, `input_tokens`, `output_tokens`, `latency_ms`, `cost_nano_usd`, `created_at`. The runtime role can only read and insert. The cost is an estimate in billionths of a US dollar, fixed when the call is made; it is null if the price was unknown.

### tenant_budgets
`tenant_id PK/FK`, `monthly_nano_usd`, `updated_at`. Only organizations with a budget of their own have a row; the others get the configured default. The runtime role can only read it. The owner role changes it through the operator command.

The function `total_cost_since(since)` runs with the owner's rights and returns the summed cost of all organizations as one number. It is the only way for the runtime role to learn anything across organizations here.

### audit_events
`id UUID PK`, `tenant_id FK`, `actor_user_id`, `action`, `resource_type`, `resource_id`, `outcome`, `request_id`, `metadata JSONB`, `created_at`. Never store raw secrets or email addresses. The runtime role can only read and insert.

## Relationships
```mermaid
erDiagram
 USERS ||--o{ MEMBERSHIPS : has
 TENANTS ||--o{ MEMBERSHIPS : contains
 TENANTS ||--o{ DOCUMENTS : owns
 DOCUMENTS ||--o{ DOCUMENT_CHUNKS : contains
 DOCUMENTS ||--o| INGESTION_JOBS : awaits
 TENANTS ||--o{ CONVERSATIONS : owns
 CONVERSATIONS ||--o{ MESSAGES : contains
 MESSAGES ||--o{ MESSAGE_CITATIONS : cites
 DOCUMENTS ||--o{ MESSAGE_CITATIONS : supports
 TENANTS ||--o{ INTEGRATIONS : connects
 TENANTS ||--o{ WORKFLOW_SETTINGS : configures
 TENANTS ||--o{ USAGE_RECORDS : causes
 TENANTS ||--o| TENANT_BUDGETS : "is limited by"
 TENANTS ||--o{ WORKFLOW_RUNS : owns
 INTEGRATIONS |o--o{ WORKFLOW_SETTINGS : serves
 INTEGRATIONS |o--o{ WORKFLOW_RUNS : receives
 WORKFLOW_RUNS ||--o| WORKFLOW_JOBS : awaits
```

## RLS context
Only `app/infrastructure/database/session.py` sets these transaction-local settings:

| Setting | Set after | Gives access to |
|---|---|---|
| `app.auth_issuer`, `app.auth_subject` | token verification | the caller's user row |
| `app.user_id` | user resolution | reading the caller's memberships and organizations; together with `app.tenant_id`, their conversations |
| `app.tenant_id` | membership check, or a valid invitation | that tenant's data |
| `app.invitation_hash` | receiving an invitation token | reading that one invitation |
| `app.job_dispatch` | nothing; used only for sending waiting jobs and counting them | reading the job lists of every tenant |

## RLS pattern
Enable and force RLS on tenant-owned tables. Example policy (adapt to actual runtime role and transaction setup):
```sql
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents FORCE ROW LEVEL SECURITY;
CREATE POLICY documents_tenant_policy ON documents
USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
```
`NULLIF` matters: after a transaction-local setting ends, a pooled connection can return an empty string, and casting that to `uuid` raises an error instead of matching no rows.

Set tenant context transaction-locally only after verifying membership, e.g. `SET LOCAL` or `set_config(..., true)`. Never use persistent session state with pooled connections. Runtime DB role must not bypass RLS. Add policies for every tenant-owned table and test SELECT/INSERT/UPDATE/DELETE with missing and incorrect tenant context.

## Indexes
Evaluate indexes for memberships, documents by tenant/status/date, chunks by tenant/document, workflow runs, and usage by tenant/date. Search was measured in Phase 4 (ADR-021). Benchmark and inspect query plans before tuning.
