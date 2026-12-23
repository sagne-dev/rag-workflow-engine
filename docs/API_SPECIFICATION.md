# API Specification

Base path: `/api/v1`. All endpoints require authentication except explicitly public health endpoints. Tenant context comes from verified membership, never from an untrusted browser parameter alone.

## Conventions
- UUID IDs, UTC ISO-8601 timestamps.
- Lists take `limit` (1–100, default 50) and `offset`, and return `items`, `limit`, `offset`, and `total`.
- Unknown request fields are rejected.
- Send `Authorization: Bearer <access token>`.
- Request/correlation ID.
- Stable error codes.
- Never expose stack traces, secrets, or raw provider errors.

Example error:
```json
{"error":{"code":"TENANT_ACCESS_DENIED","message":"You do not have access to this resource.","request_id":"req_example"}}
```

## Endpoints

### Health
- `GET /health/live`
- `GET /health/ready`

### Identity and tenants
- `GET /auth/me`
- `POST /tenants` — `name` and `slug`. Any signed-in user; the creator becomes owner.
- `GET /tenants` — the caller's organizations and role in each.
- `GET /tenants/{tenant_id}`
- `PATCH /tenants/{tenant_id}` — `name` only; the slug never changes.

### Members
- `GET /tenants/{tenant_id}/members`
- `PATCH /tenants/{tenant_id}/members/{user_id}` — `role` only.
- `DELETE /tenants/{tenant_id}/members/{user_id}` — remove a member, or leave by passing your own ID.

### Invitations
- `POST /tenants/{tenant_id}/invitations` — `email` and `role`. The response contains the token, once. No email is sent.
- `GET /tenants/{tenant_id}/invitations` — not yet accepted or revoked, including expired ones.
- `DELETE /tenants/{tenant_id}/invitations/{invitation_id}` — revoke.
- `POST /invitations/accept` — `token` in the body.

### Identity and tenancy errors
| Status | Codes |
|---|---|
| 400 | `INVALID_INVITATION` (unknown, expired, used, or revoked) |
| 401 | `NOT_AUTHENTICATED` |
| 403 | `TENANT_ACCESS_DENIED` (missing or not yours), `PERMISSION_DENIED`, `EMAIL_REQUIRED`, `EMAIL_NOT_VERIFIED`, `INVITATION_EMAIL_MISMATCH` |
| 404 | `MEMBER_NOT_FOUND`, `INVITATION_NOT_FOUND` |
| 409 | `SLUG_TAKEN`, `LAST_OWNER`, `ALREADY_MEMBER`, `INVITATION_EXISTS` |
| 422 | `VALIDATION_ERROR` |
| 503 | `AUTH_UNAVAILABLE` (login server cannot be reached) |

### Documents
Every request needs the header `X-Tenant-ID: <organization ID>`. It selects an organization but grants nothing; membership is checked each time.

- `POST /documents` — multipart form with one `file`. Returns `202` and the document. Processing continues in the background.
- `GET /documents` — newest first; optional `status` filter.
- `GET /documents/{document_id}`
- `DELETE /documents/{document_id}` — permanent. The document disappears at once; its file and text are erased shortly afterwards.
- `POST /documents/{document_id}/reprocess` — index a finished or failed document again. Returns `202`.

Files must be PDF or UTF-8 text (`.pdf`, `.txt`, `.md`), at most 20 MB and 500 pages. A user can upload or reprocess 20 times per minute, an organization 60 times, and an organization can hold 1,000 documents. All limits are configurable. The same file cannot be added twice to one organization.

`status` is `queued`, `processing`, `indexed`, or `failed`. A failed document has an `error_code`:

| Code | Meaning |
|---|---|
| `NO_TEXT_FOUND` | No text, for example a scanned PDF. Text recognition (OCR) is not supported. |
| `PDF_ENCRYPTED` | The PDF needs a password. |
| `PDF_DAMAGED` | The PDF cannot be read. |
| `PDF_TOO_COMPLEX` | Reading the PDF took too much time or memory. |
| `TOO_MANY_PAGES`, `TEXT_TOO_LONG` | Over the limit. |
| `EMBEDDING_REJECTED` | The AI provider refused the text. |
| `PROCESSING_FAILED` | Repeated temporary failures. Reprocessing may succeed. |

| Status | Error codes |
|---|---|
| 403 | `TENANT_ACCESS_DENIED`, `PERMISSION_DENIED` |
| 404 | `DOCUMENT_NOT_FOUND` |
| 409 | `DOCUMENT_EXISTS`, `DOCUMENT_LIMIT_REACHED`, `DOCUMENT_BUSY` (already being processed) |
| 413 | `FILE_TOO_LARGE`, `REQUEST_TOO_LARGE` |
| 415 | `FILE_TYPE_NOT_SUPPORTED` |
| 422 | `VALIDATION_ERROR`, `FILE_MISSING`, `FILE_EMPTY` |
| 429 | `RATE_LIMITED`, with a `Retry-After` header |
| 503 | `TEMPORARILY_UNAVAILABLE` (limits cannot be checked) |

### Conversations and chat
- `POST /conversations`
- `GET /conversations`
- `GET /conversations/{conversation_id}`
- `POST /chat/query`

Example chat request:
```json
{"conversation_id":"uuid","question":"What is our leave policy?","top_k":8}
```
Response includes assistant message, validated citations (`document_id`, name, `chunk_id`, page, quote), and usage. If evidence is inadequate, the answer must say so.

### Search
- `POST /search` with query and limit. Return only authorized tenant-owned chunks.

### Workflows
- `GET /workflows`
- `POST /workflows` (admin)
- `POST /workflows/{workflow_id}/runs`
- `GET /workflow-runs/{run_id}`
- `POST /workflow-runs/{run_id}/approve`
- `POST /workflow-runs/{run_id}/cancel`

Workflow run request:
```json
{"idempotency_key":"unique-client-key","input":{"subject":"Damaged product","description":"Item arrived damaged"}}
```

### Integrations
- `GET /integrations`
- `POST /integrations`
- `POST /integrations/{integration_id}/test`
- `DELETE /integrations/{integration_id}`

Never return credentials in API responses.

### Usage
- `GET /usage/summary`
- `GET /usage/events`

## Initial role matrix
| Capability | Owner | Admin | Member | Viewer |
|---|---:|---:|---:|---:|
| View authorized documents | Yes | Yes | Yes | Yes |
| Upload documents | Yes | Yes | Yes | No |
| Delete documents | Yes | Yes | Own uploads | No |
| Reprocess documents | Yes | Yes | No | No |
| Ask questions | Yes | Yes | Yes | Yes |
| View organization | Yes | Yes | Yes | Yes |
| Rename organization | Yes | Yes | No | No |
| View members | Yes | Yes | No | No |
| Manage members and viewers | Yes | Yes | No | No |
| Manage admins and owners | Yes | No | No | No |
| Leave organization | Yes, unless last owner | Yes | Yes | Yes |
| Configure integrations | Yes | Yes | No | No |
| Configure workflows | Yes | Yes | No | No |
| Approve sensitive actions | Yes | Configurable | No | No |
| View usage | Yes | Yes | No | No |

Enforce all permissions in backend services, not only by hiding UI controls.
