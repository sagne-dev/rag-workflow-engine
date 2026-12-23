# Testing Strategy

## Running database tests
Tests marked `integration` need the containers and use a disposable `rag_engine_test` database, never the development one. Set `TEST_DATABASE_SUFFIX` to give each pytest process its own when running several at once.

Ingestion tests run the worker's pipeline directly, so failures such as a crashed worker or a deletion during processing can be timed exactly. AI providers are replaced by the local fake one; tests never call OpenAI.

## Unit tests
Chunking, normalization, content hashing, RRF ranking, authorization decisions, workflow transitions, usage calculations, and citation validation.

## Integration tests
FastAPI + PostgreSQL, RLS using the runtime DB role, Alembic migrations, Redis/Celery, storage adapter, and deterministic fake AI providers.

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
Maintain versioned golden questions with expected relevant chunk IDs, answer facts, required citations, and expected abstention cases. Track Recall@k, MRR/nDCG, answer correctness, faithfulness, citation precision, abstention, latency, and estimated cost. Do not rely only on an LLM judge.

## CI
Run backend format/lint/type checks/tests, frontend lint/type/tests/build, migration validation, and security-focused tests. Report actual commands and results; never claim tests passed unless they ran.
