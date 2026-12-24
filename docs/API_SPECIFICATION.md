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

Files must be PDF or UTF-8 text (`.pdf`, `.txt`, `.md`), at most 20 MB and 500 pages. A user can upload or reprocess 20 times per minute, an organization 60 times, and an organization can hold 1,000 documents with 1,000 MB together. All limits are configurable. The same file cannot be added twice to one organization.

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
| `BUDGET_REACHED`, `SERVICE_BUDGET_REACHED` | The AI budget was used up. Reprocess the document when there is budget again. |

| Status | Error codes |
|---|---|
| 403 | `TENANT_ACCESS_DENIED`, `PERMISSION_DENIED` |
| 404 | `DOCUMENT_NOT_FOUND` |
| 409 | `DOCUMENT_EXISTS`, `DOCUMENT_LIMIT_REACHED`, `STORAGE_LIMIT_REACHED`, `DOCUMENT_BUSY` (already being processed), `BUDGET_REACHED` |
| 413 | `FILE_TOO_LARGE`, `REQUEST_TOO_LARGE` |
| 415 | `FILE_TYPE_NOT_SUPPORTED` |
| 422 | `VALIDATION_ERROR`, `FILE_MISSING`, `FILE_EMPTY` |
| 429 | `RATE_LIMITED`, with a `Retry-After` header |
| 503 | `TEMPORARILY_UNAVAILABLE` (limits cannot be checked), `SERVICE_BUDGET_REACHED` |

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
| 409 | `CONVERSATION_FULL`, `SOURCE_DELETED` (a cited document was deleted while answering; ask again), `BUDGET_REACHED` |
| 422 | `VALIDATION_ERROR`, `QUESTION_TOO_LONG` |
| 429 | `RATE_LIMITED`, with a `Retry-After` header |
| 503 | `AI_UNAVAILABLE`, `ASSISTANT_BUSY`, `SERVICE_BUDGET_REACHED`, `TEMPORARILY_UNAVAILABLE` (limits cannot be checked) |

### Requests
These also need the `X-Tenant-ID` header. Viewers may not use them. An action is something that can be requested; the list is part of the application. So far there is `report_problem`, with `title` (3–120 characters, one line), `description` (up to 5,000), and `priority` (`low`, `normal`, `high`).

- `GET /workflows` — every action with its destination and approval settings. Without a destination, it is off.
- `PATCH /workflows/{action}` — `integration_id` (null switches it off), and for owners only `approval_required` and `admins_can_approve`. Doing without approval is possible only while the organization has a single member.
- `POST /workflows/{action}/draft` — `text`. AI fills in the form and returns it as `input`. Nothing is requested or saved. Counts as a question and can take a minute.
- `POST /workflow-runs` — request an action. Returns `202`.
- `GET /workflow-runs` — `view=mine` (default), `all` (owners and admins), or `to_decide` (what the caller can approve or reject).
- `GET /workflow-runs/{run_id}` — with the exact text, the destination, and in `allowed` what the caller may do with it now. Only the person who asked, owners, and admins see it.
- `POST /workflow-runs/{run_id}/approve` and `/reject` — other people's requests only.
- `POST /workflow-runs/{run_id}/cancel` — one's own, while it waits.
- `POST /workflow-runs/{run_id}/check` — owners and admins, for an `unclear` request: look for the ticket again and create it if it is missing.

```json
{
  "action": "report_problem",
  "idempotency_key": "uuid made once for each form",
  "input": {"title": "Damaged product", "description": "It arrived damaged.", "priority": "normal"}
}
```

Sending the same key and content again returns the same request. A user can make 10 requests per minute (configurable).

`status` is `waiting`, `queued`, `running`, `succeeded`, `failed`, `unclear` (it may or may not have arrived), `rejected`, `cancelled`, or `expired` (nobody decided within seven days). After `failed` or `unclear`, `error_code` gives the reason:

| Code | Meaning |
|---|---|
| `NO_ANSWER` | GitHub gave no usable answer in six attempts. |
| `REQUESTER_NOT_ALLOWED` | The person asking has left or may no longer make requests. |
| `DESTINATION_CHANGED` | The action leads somewhere else now, or its connection was removed. |
| `CONNECTION_REMOVED` | The connection was removed before the ticket could be looked for. |
| `TICKET_REFUSED` | GitHub refused the ticket. |
| `TOKEN_UNREADABLE` | The encryption key has changed. Enter the token again. |
| those under Integrations | The token or the repository has a problem. |

| Status | Error codes |
|---|---|
| 403 | `TENANT_ACCESS_DENIED`, `PERMISSION_DENIED`, `OWN_REQUEST` (someone else has to decide) |
| 404 | `RUN_NOT_FOUND`, `INTEGRATION_NOT_FOUND` |
| 409 | `ACTION_OFF`, `APPROVAL_NEEDED`, `DESTINATION_CHANGED`, `IDEMPOTENCY_KEY_REUSED`, `RUN_STATUS_CHANGED` |
| 422 | `VALIDATION_ERROR`; for drafts `QUESTION_TOO_LONG` and `DRAFT_NOT_POSSIBLE` |
| 429 | `RATE_LIMITED`, with a `Retry-After` header |
| 503 | `TEMPORARILY_UNAVAILABLE`; for drafts also `AI_UNAVAILABLE`, `ASSISTANT_BUSY`, and `SERVICE_BUDGET_REACHED`. Drafts can also give 409 `BUDGET_REACHED` |

### Integrations
Connections to other systems, for owners and admins, with the `X-Tenant-ID` header. No response ever contains a token.

- `GET /integrations` — and in `available_providers`, what can be connected on this installation. An organization can have 20 connections.
- `POST /integrations` — `{"provider": "github", "repository": "owner/name", "token": "github_pat_…"}`, or `{"provider": "fake"}` for practice. GitHub is asked first whether the token works.
- `PUT /integrations/{integration_id}/token` — replace an expired token.
- `DELETE /integrations/{integration_id}` — also switches off the actions that used it.

| Status | Error codes |
|---|---|
| 403 | `TENANT_ACCESS_DENIED`, `PERMISSION_DENIED` |
| 404 | `INTEGRATION_NOT_FOUND` |
| 409 | `INTEGRATION_EXISTS`, `INTEGRATION_LIMIT_REACHED` |
| 422 | `VALIDATION_ERROR`, `PROVIDER_NOT_AVAILABLE`, `TOKEN_REFUSED`, `TOKEN_NOT_ALLOWED`, `REPOSITORY_NOT_FOUND`, `REPOSITORY_PUBLIC`, `REPOSITORY_MOVED`, `REPOSITORY_ARCHIVED`, `ISSUES_OFF` |
| 429 | `RATE_LIMITED` (10 attempts per minute), with a `Retry-After` header |
| 503 | `PROVIDER_NO_ANSWER`, `TEMPORARILY_UNAVAILABLE` |

### Usage
These also need the `X-Tenant-ID` header. Only owners and admins may use them. No response says who made a call.

- `GET /usage/summary` — `month` (`YYYY-MM`, default the current one): the month's estimated cost and budget, calls for each day, calls for each kind and AI model, and the storage in use.
- `GET /usage/events` — `month`, `limit`, `offset`: every single AI call with its kind, model, tokens, duration, and estimated cost.

Costs are estimates in US dollars from the providers' price lists. `cost_usd` is null, and `unpriced_calls` above zero, where a price was unknown. Months and days are in UTC.

### Budgets
Each organization has a monthly budget, and all of them together have one as well. Once either is used up, searching, asking, AI form filling, uploading, and reprocessing are refused until the next month or a higher budget. Everything else, such as reading conversations and making requests, still works. Calls that are already running are finished, so spending can end slightly above the budget. Only the operator changes budgets.

| Status | Error code | Meaning |
|---|---|---|
| 409 | `BUDGET_REACHED` | The organization's own budget is used up. |
| 503 | `SERVICE_BUDGET_REACHED` | The budget of the whole platform is used up. |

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
| Make requests, see own | Yes | Yes | Yes | No |
| See all requests | Yes | Yes | No | No |
| Approve or reject others' requests | Yes | If an owner allows it | No | No |
| Manage connections, choose where actions lead | Yes | Yes | No | No |
| Decide whether approval is needed and whether admins approve | Yes | No | No | No |
| View usage | Yes | Yes | No | No |

Enforce all permissions in backend services, not only by hiding UI controls.
