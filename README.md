# Multi-Tenant RAG & Workflow Integration Engine

Organizations upload documents, ask questions, and get answers in which **every statement carries an exact quote that the server has checked against the source**. People can also request actions, such as a GitHub issue, that run only after someone else approves them.

`Next.js` · `FastAPI` · `PostgreSQL + pgvector` · `Celery + Redis` · `Keycloak` · OpenAI, Anthropic, or Gemini

## Scorecard
Measured on 2026-12-25 by [`measure_answers.py`](services/api/tests/evaluation/measure_answers.py) with Gemini's **free** plan (`gemini-3.1-flash-lite`, `gemini-embedding-2`):

| Measure | Result |
|---|---|
| Questions passed | **58 of 58** (target: 90%) |
| Answered with the right facts and sources | 46 of 46 |
| Admitted that the documents have no answer | 12 of 12 |
| Recall@3 / @8 of the needed documents | 98% / 100% (49 and 50 of 50) |
| First search result is a needed document | 46 of 46 |
| Time per question, median | 2.7 s |
| Time per question, 95th percentile | 65 s: 11 of 58 questions stalled on the free plan |
| Search in 50,000 passages of one organization | 1.4–2.2 s, without an index |

The test set is made up: 27 short documents, 20 of them near-identical, one hostile. It catches regressions; it does not prove quality on real documents.

## Architecture
```mermaid
flowchart TD
    Browser --> Web[Next.js web app]
    Web -->|sign-in| Login[Keycloak]
    Web --> API[FastAPI]
    API -->|search, row-level security| DB[(PostgreSQL + pgvector)]
    API -->|questions + passages| AI[AI provider]
    API -->|jobs| Queue[(Redis)]
    Queue --> Worker[Celery worker]
    Worker -->|chunks + embeddings| DB
    Worker -->|embed| AI
    Worker -->|approved requests only| GitHub[GitHub Issues]
```

## What is worth a look
- **Isolation twice:** the API checks membership, and PostgreSQL row-level security enforces it again.
- **No unchecked answers:** a quote that is not in the document means the answer is not shown.
- **AI without power:** it has no tools or database access. It drafts a form; one person sends it and another approves it.
- **Hybrid search:** by meaning and by rare words, merged with reciprocal rank fusion.
- **Operations:** encrypted backups, updates that can be undone, metrics, and monthly AI budgets. CI starts the production setup, backs it up, and restores it.

## Run it
You need Docker Desktop, Node.js 24.15 or later, and PowerShell. No AI key is needed: local stand-ins replace the AI.

```powershell
Copy-Item .env.example .env
npm --prefix apps/web run setup
docker compose up --build --detach --wait postgres redis keycloak api worker scheduler
npm --prefix apps/web ci
npm --prefix apps/web run dev
```

Open http://localhost:3000 and sign in as `alice`; the password of this local test user is in `infra/keycloak/realm.json`. [Development](docs/DEVELOPMENT.md) covers real AI (Gemini's free plan works), GitHub, and all checks.

## Known limitations & how I'd scale this 10×
Not yet hosted for real users. What would break first:

| Today | At 10× |
|---|---|
| **Exact `pgvector` scan:** perfect recall, but slower with every passage | Past about 50,000 passages per organization: HNSW. It filters by tenant *after* searching, so with iterative scans or partitions, checked against exact results |
| **Word search** is the slower half; row-level security rules out a GIN index | A search engine with a strict tenant filter |
| **One server:** a failure stops everything and can lose 24 hours of data | Managed PostgreSQL with point-in-time recovery, S3 for files, several API containers |
| **One worker**, two jobs at a time | Workers that scale with the queue, with fair shares per tenant |
| **One AI provider**, and slow calls make people wait | Paid plan, shorter timeouts, streaming, a second provider as fallback |
| **58 made-up questions** | Real questions, asked before every model change |

## Documentation
[Development](docs/DEVELOPMENT.md) · [System design](docs/SYSTEM_DESIGN.md) · [Database](docs/DATABASE_DESIGN.md) · [API](docs/API_SPECIFICATION.md) · [Security](docs/SECURITY.md) · [Operations](docs/OPERATIONS.md) · [Testing](docs/TESTING_STRATEGY.md) · [Decisions](docs/DECISIONS.md)

[MIT License](LICENSE)
