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
`id UUID PK`, `tenant_id FK`, `uploaded_by FK`, `filename`, `mime_type`, `size_bytes`, `storage_key`, `content_sha256`, `status`, `error_code`, `metadata JSONB`, `created_at`, `updated_at`, `indexed_at`. Status: queued, processing, indexed, failed, archived.

### document_chunks
`id UUID PK`, `tenant_id FK`, `document_id FK`, `chunk_index`, `content`, `content_hash`, `page_number`, `section_title`, `token_count`, `embedding VECTOR(n)`, `search_vector TSVECTOR`, `metadata JSONB`, `created_at`. Ensure chunk tenant matches document tenant using composite constraints or equivalent safeguards.

### conversations
`id UUID PK`, `tenant_id FK`, `created_by FK`, `title`, `created_at`, `updated_at`.

### messages
`id UUID PK`, `tenant_id FK`, `conversation_id FK`, `role`, `content`, `model_provider`, `model_name`, `input_tokens`, `output_tokens`, `latency_ms`, `created_at`.

### message_citations
`id UUID PK`, `tenant_id FK`, `message_id FK`, `document_id FK`, `chunk_id FK`, `quote`, `page_number`, `rank`, `created_at`. Verify cited chunk belongs to the same tenant and document.

### workflow_definitions
`id UUID PK`, `tenant_id FK`, `name`, `description`, `workflow_key`, `input_schema JSONB`, `enabled`, `requires_approval`, `created_by`, timestamps.

### workflow_runs
`id UUID PK`, `tenant_id FK`, `workflow_id FK`, `requested_by FK`, `status`, `idempotency_key`, `input_redacted JSONB`, `result_summary JSONB`, `error_code`, `started_at`, `finished_at`, `created_at`. Unique `(tenant_id, idempotency_key)`.

### integrations
`id UUID PK`, `tenant_id FK`, `provider`, `display_name`, `status`, `secret_reference`, `configuration JSONB`, timestamps. Store secret-manager references, never raw secrets.

### usage_records
`id UUID PK`, `tenant_id FK`, `user_id`, `operation`, `provider`, `model`, `input_tokens`, `output_tokens`, `estimated_cost`, `latency_ms`, `created_at`. Label cost as estimated.

### audit_events
`id UUID PK`, `tenant_id FK`, `actor_user_id`, `action`, `resource_type`, `resource_id`, `outcome`, `request_id`, `metadata JSONB`, `created_at`. Never store raw secrets or email addresses. The runtime role can only read and insert.

## Relationships
```mermaid
erDiagram
 USERS ||--o{ MEMBERSHIPS : has
 TENANTS ||--o{ MEMBERSHIPS : contains
 TENANTS ||--o{ DOCUMENTS : owns
 DOCUMENTS ||--o{ DOCUMENT_CHUNKS : contains
 TENANTS ||--o{ CONVERSATIONS : owns
 CONVERSATIONS ||--o{ MESSAGES : contains
 MESSAGES ||--o{ MESSAGE_CITATIONS : cites
 DOCUMENT_CHUNKS ||--o{ MESSAGE_CITATIONS : supports
 TENANTS ||--o{ WORKFLOW_DEFINITIONS : configures
 WORKFLOW_DEFINITIONS ||--o{ WORKFLOW_RUNS : executes
```

## RLS context
Only `app/infrastructure/database/session.py` sets these transaction-local settings:

| Setting | Set after | Gives access to |
|---|---|---|
| `app.auth_issuer`, `app.auth_subject` | token verification | the caller's user row |
| `app.user_id` | user resolution | reading the caller's memberships and organizations |
| `app.tenant_id` | membership check, or a valid invitation | that tenant's data |
| `app.invitation_hash` | receiving an invitation token | reading that one invitation |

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
Evaluate indexes for memberships, documents by tenant/status/date, chunks by tenant/document, GIN full-text search, pgvector search, messages by conversation/date, workflow runs, and usage by tenant/date. Benchmark and inspect query plans before tuning.
