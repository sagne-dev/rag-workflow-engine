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
- `GET /tenants` — the caller's organizations and role in each. `permissions` and `manageable_roles` list what that role may do and whom it may invite, change, or remove, so that clients can hide the rest. They are only a hint: every request is checked.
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

### Search, questions and conversations
These also need the `X-Tenant-ID` header. All four roles may use them.

- `POST /search` — `query`, and `limit` (1–20, default 8). Returns the best passages with document, file name, and page.
- `POST /chat/query` — `question`, and optionally `conversation_id` to continue a conversation. Without it, a new one starts. Can take a minute.
- `GET /conversations` — the caller's own, most recently used first.
- `GET /conversations/{conversation_id}` — with all messages.
- `DELETE /conversations/{conversation_id}` — permanent.

A conversation can be seen only by the person who started it. For anyone else, including owners, it does not exist.

```json
{
  "conversation_id": "uuid",
  "answer": {
    "id": "uuid",
    "role": "assistant",
    "outcome": "answered",
    "parts": [
      {
        "text": "Refunds take 14 days.",
        "citations": [
          {"document_id": "uuid", "filename": "policy.pdf", "page_number": 2, "quote": "Refunds are paid within 14 days."}
        ],
        "source_deleted": false
      }
    ],
    "created_at": "2026-12-23T10:00:00Z"
  }
}
```

| `outcome` | Meaning |
|---|---|
| `answered` | Every part has at least one quote, found word for word in the document. |
| `not_found` | The documents do not contain the answer. `parts` is empty. |
| `unverified` | The AI gave no answer with real quotes, even when asked again. `parts` is empty. |

`source_deleted` means that a document behind this part has been deleted since. Its quotes are gone; the text of the answer remains.

A question can have 2,000 characters and a conversation 100 questions. A user can ask 10 questions and search 30 times per minute; an organization can ask 500 questions per day (UTC). All but the conversation length are configurable.

| Status | Error codes |
|---|---|
| 403 | `TENANT_ACCESS_DENIED` |
| 404 | `CONVERSATION_NOT_FOUND` |
| 409 | `CONVERSATION_FULL`, `SOURCE_DELETED` (a cited document was deleted while answering; ask again) |
| 422 | `VALIDATION_ERROR`, `QUESTION_TOO_LONG` |
| 429 | `RATE_LIMITED`, with a `Retry-After` header |
| 503 | `AI_UNAVAILABLE`, `ASSISTANT_BUSY`, `TEMPORARILY_UNAVAILABLE` (limits cannot be checked) |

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
| Search and ask questions | Yes | Yes | Yes | Yes |
| See or delete conversations | Own | Own | Own | Own |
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
