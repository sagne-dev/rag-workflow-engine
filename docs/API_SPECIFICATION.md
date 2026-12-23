# API Specification

Base path: `/api/v1`. All endpoints require authentication except explicitly public health endpoints. Tenant context comes from verified membership, never from an untrusted browser parameter alone.

## Conventions
- UUID IDs, UTC ISO-8601 timestamps.
- Consistent pagination.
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
- `POST /tenants`
- `GET /tenants`
- `GET /tenants/{tenant_id}`
- `PATCH /tenants/{tenant_id}`

### Members
- `GET /tenants/{tenant_id}/members`
- `POST /tenants/{tenant_id}/invitations`
- `PATCH /tenants/{tenant_id}/members/{user_id}`
- `DELETE /tenants/{tenant_id}/members/{user_id}`

### Documents
- `POST /documents` — multipart upload, returns `202 Accepted` and document ID/status.
- `GET /documents` — paginated list and status filter.
- `GET /documents/{document_id}`
- `DELETE /documents/{document_id}`
- `POST /documents/{document_id}/reprocess`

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
| Upload documents | Yes | Yes | Configurable | No |
| Ask questions | Yes | Yes | Yes | Yes |
| Manage members | Yes | Yes | No | No |
| Configure integrations | Yes | Yes | No | No |
| Configure workflows | Yes | Yes | No | No |
| Approve sensitive actions | Yes | Configurable | No | No |
| View usage | Yes | Yes | No | No |

Enforce all permissions in backend services, not only by hiding UI controls.
