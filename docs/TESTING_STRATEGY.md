# Testing Strategy

## Running database tests
Tests marked `integration` need the containers and use a disposable `rag_engine_test` database, never the development one. Set `TEST_DATABASE_SUFFIX` to give each pytest process its own when running several at once.

Ingestion tests run the worker's pipeline directly, so failures such as a crashed worker or a deletion during processing can be timed exactly. AI providers are replaced by local fake ones or by replies scripted in the test, which can also delete a document or remove a member while the AI is "thinking". Tests never call a real provider.

GitHub is replaced by an imitation inside the tests, which can refuse, ask to wait, or lose the connection before or after creating an issue. Tests never contact GitHub, so whether an issue is really created has to be tried by hand with a private repository.

## Unit tests
Chunking, normalization, content hashing, RRF ranking, authorization decisions, workflow transitions, usage calculations, and citation validation.

## Integration tests
FastAPI + PostgreSQL, RLS using the runtime DB role, Alembic migrations, Redis/Celery, storage adapter, and deterministic fake AI providers.

Budget tests let one organization and then the whole platform run out, and check what stops and what keeps working.

A telemetry test receives the metrics like a monitoring service would and searches them for private text.

## Browser tests
`apps/web/tests/browser` drives the built web app in a real browser against the containers. Each test creates its own organization. They cover signing in and out, ended sessions, uploading (including files over 10 MB), asking and checking quotes, invitations, what each role sees and may do, requests from asking to the finished practice ticket, AI form filling, the usage page, isolation between organizations, requests from other websites, and the content policy.

Every page is also scanned with axe on a phone and a desktop size, and for contrast in both color schemes; pictures of them end up in `apps/web/.playwright/results`. Such scans find only some accessibility problems. No test with a screen reader has been done.

Components and helpers with rules of their own have unit tests in `apps/web/tests`.

## Production setup
`infra/production/rehearsal` runs the production setup on one computer, with its own certificate authority, a mailbox, and storage for backups. `check.sh` tests which addresses and ports are reachable. GitHub also makes a backup there and restores it. `npx playwright test -c playwright.rehearsal.config.ts` in `apps/web` registers, confirms the email address, and uploads a file; after a restore, its second test looks for them. Updates, including one to a version that destroys data and does not start, were rehearsed this way by hand, on Windows and on a Linux Docker host. Real certificates, email delivery, and a real server are not covered.

## End-to-end journeys
1. Create user and organization.
2. Add/invite a member.
3. Upload a document.
4. Wait for ingestion.
5. Ask a question.
6. Inspect citation.
7. Start workflow.
8. Approve and inspect result.

## Security tests
- Cross-tenant document metadata and file access.
- Cross-tenant vector and full-text retrieval.
- Cross-tenant conversations, messages, citations, and workflow runs.
- Missing/invalid tenant context.
- Connection-pool tenant context leakage.
- Role escalation and unauthorized actions.
- Prompt injection in retrieved text.
- Invalid/fabricated citation IDs.
- Malicious/oversized uploads and SSRF.
- Secret leakage in logs/API.

## RAG evaluation
`services/api/tests/evaluation` holds 58 questions about the documents of a made-up company, twelve of which the documents do not answer. Twenty nearly identical office guides make search work for its result. One document tries to give the AI orders, four questions are follow-ups, and others contain typos, use other languages, or need two documents.

- `test_search_quality.py` runs with the other tests. It checks that search finds the right documents, using only the local stand-ins. It says nothing about answer quality.
- `uv run pytest -s tests/evaluation/measure_answers.py` grades the providers set in `.env`: expected facts, cited documents, admitting not to know, ignoring hostile text, recall (how many needed documents are behind the first 1, 3, and 8 passages), seconds, and tokens. The target is 90 percent. It never runs by itself: OpenAI and Anthropic cost money, and Gemini's free plan has a daily limit, after which it can continue the next day. Repeat it after changing a model, the instructions, or search.

Result on 2026-12-25 with Gemini's free plan (`gemini-3.1-flash-lite`, `gemini-embedding-2`): 58 of 58 correct; 46, 49, and 50 of 50 needed documents within the first 1, 3, and 8 passages (four questions need two documents, so 46 is the most that one passage can reach); 2.7 seconds for the middle question. Eleven questions took 13 to 68 seconds because calls stalled or were retried, mostly just over the 60-second timeout. The earlier 31 questions also all passed.

The grading compares fixed facts and does not use a second AI as judge. The questions are few and simple, so a good result does not prove quality on real documents.

`uv run pytest -s tests/performance/measure_search.py` measures search speed with 50,000 passages. It takes about a minute. On 2026-12-25 two runs took 2.15 and 1.41 seconds for both rankings together. The first exceeded the test's limit of 2 seconds while the computer was busy, so run it on a quiet one.

## CI
Run backend format/lint/type checks/tests, frontend lint/type/tests/build, browser tests, the production setup, known weaknesses in packages, migration validation, and security-focused tests. Report actual commands and results; never claim tests passed unless they ran.
