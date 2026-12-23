# Security Requirements

## Trust boundaries
Treat browser input, uploaded files, extracted text, retrieved chunks, model output, webhook payloads, and user-supplied URLs as untrusted.

## Authentication and authorization
- Validate token signature, issuer, audience, expiry, and claims.
- Resolve internal user and active tenant membership.
- Apply least-privilege roles.
- Re-check access for documents, conversations, citations, workflow runs, and exports.
- Prevent privilege escalation and accidental removal of the last owner.
- Access tokens stay valid until they expire, but membership and role are read on every request, so removal from an organization takes effect immediately.
- Removing a member does not revoke invitations they created; review open invitations as well.

## Tenant isolation
- Verify membership in the API.
- Apply RLS to every tenant-owned table.
- Use transaction-local tenant context.
- Use composite constraints to prevent cross-tenant references.
- Ensure runtime DB role does not bypass RLS.
- Test cross-tenant reads, writes, search, citations, caches, and workflow execution.
- Cache keys must include tenant and authorization/source-version scope.

## File security
- Login, membership, role, and rate limits are checked before the file is read. If the limits cannot be checked, uploads are refused.
- Only PDF and UTF-8 text are accepted, judged by content as well as name. The size limit applies while the file arrives.
- Files are stored privately under server-generated keys. The original name is only displayed, never used as a path.
- PDFs are parsed in a separate process with time and page limits and no access to secrets through its environment. On Linux it also has memory and CPU limits. It still runs as the worker's user, with that user's network and file access.
- Embedded scripts are never executed. Files are not scanned for viruses, and originals cannot be downloaded.
- With `EMBEDDING_PROVIDER=openai`, document text is sent to OpenAI.
- Deleting a document erases its file, chunks, and record from the live system. Audit events, usage records, and any database backups remain.
- A crash at the exact moment an upload is saved can leave a private file without a record. Nothing can reach it, but nothing removes it either.
- Protect URL ingestion against SSRF.

## RAG and prompt injection
- Retrieved content is untrusted reference data, never instruction.
- Delimit retrieved text in prompts.
- Do not rely on prompts as the only security control.
- Validate model output against schemas.
- Validate citation IDs against authorized retrieved chunks.
- Never reveal secrets, hidden prompts, or cross-tenant content.

## Workflow security
- Allowlisted tools only.
- Strict input schemas.
- Server-side permission checks.
- Explicit confirmation/approval for sensitive actions.
- Idempotency keys and audit records.
- Timeouts and bounded retries.
- No arbitrary model-generated SQL, shell, Python, or code execution.
- Integration credentials use least privilege and secret-manager references.

## Privacy and operations
- Minimize PII.
- Redact sensitive values where appropriate before external model calls.
- Avoid logging full documents, secrets, or raw prompts by default.
- Define retention, deletion, export, and backup policies.
- Use CORS allowlists, HTTPS, secure headers, rate limits, request limits, dependency updates, and least-privilege credentials.
- Do not claim regulatory compliance without assessment.

## Required negative tests
Cross-tenant access to documents, chunks, conversations, citations, workflow runs, and usage must fail. Missing tenant context must return no tenant data. Pooled connections must not retain prior tenant context. Viewer actions must be restricted. Secrets must not appear in logs or API responses.
