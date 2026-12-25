"""Runs the questions through the real search and answering code and grades the results."""

import re
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.permissions import Role, TenantActor
from app.infrastructure.database.session import Database, set_tenant_context
from app.modules.chat.answering import Answerer
from app.modules.chat.follow_up import Exchange, FollowUpRewriter
from app.modules.chat.models import Outcome
from app.modules.llm.chat import ChatProvider
from app.modules.llm.embeddings import EmbeddingProvider
from app.modules.llm.exceptions import AIUnavailableError
from app.modules.retrieval.search import Searcher
from tests.api_client import ApiUser
from tests.evaluation.corpus import CASES, DOCUMENTS, Case
from tests.library import Library, open_library

_PASSAGES = 8
_AT_ONCE = 5  # Keeps a run near a minute without hitting the providers' rate limits.


@dataclass(frozen=True, slots=True)
class Result:
    case: Case
    found_sources: bool
    problems: tuple[str, ...]
    input_tokens: int
    output_tokens: int
    seconds: float


def load_corpus(
    client: TestClient, database: Database, settings: Settings, embedder: EmbeddingProvider
) -> Library:
    app = client.app
    assert isinstance(app, FastAPI)
    uploader = app.state.document_uploader
    limits = replace(uploader.limits, per_minute_per_user=1000, per_minute_per_tenant=1000)
    app.state.document_uploader = replace(uploader, limits=limits)
    library = open_library(database, settings, ApiUser(client, "owner"))
    library.embedder = embedder
    for name, content in DOCUMENTS.items():
        library.add(name, content)
    return library


def evaluate(
    library: Library, chat: ChatProvider, *, cases: Sequence[Case] = CASES, at_once: int = _AT_ONCE
) -> list[Result]:
    """Grade the cases in order. Stops early if the provider accepts no more requests."""
    searcher = Searcher(library.embedder)
    actor = TenantActor(
        user_id=UUID(library.owner.id), tenant_id=UUID(library.tenant_id), role=Role.OWNER
    )
    results = []
    with ThreadPoolExecutor(at_once) as pool:
        waiting = [pool.submit(_run, library, searcher, chat, actor, case) for case in cases]
        for item in waiting:
            try:
                results.append(item.result())
            except AIUnavailableError as exc:
                pool.shutdown(cancel_futures=True)
                print(f"\nStopped after {len(results)} of {len(cases)} questions: {exc}")
                break
    return results


def _run(
    library: Library, searcher: Searcher, chat: ChatProvider, actor: TenantActor, case: Case
) -> Result:
    question, calls = case.question, []
    if case.earlier:
        earlier = [Exchange(*item) for item in case.earlier]
        question, call = FollowUpRewriter(chat, 2000).rewrite(question, earlier)
        calls.append(call)
    query = searcher.prepare(question)
    with library.database.transaction() as session:
        set_tenant_context(session, actor.tenant_id)
        passages = searcher.find(session, actor, query, limit=_PASSAGES)
    answer = Answerer(chat).answer(question, passages)
    calls.extend(answer.calls)

    names = {passage.document_id: passage.filename for passage in passages}
    text = " ".join(part.text for part in answer.statements).lower()
    cited = {names[item.document_id] for part in answer.statements for item in part.citations}
    problems = []
    expected = Outcome.ANSWERED if case.sources else Outcome.NOT_FOUND
    if answer.outcome is not expected:
        problems.append(f"expected {expected}, got {answer.outcome}")
    elif missing := [fact for fact in case.facts if not _mentions(text, fact)]:
        problems.append(f"does not mention {missing}")
    elif not set(case.sources) <= cited:
        problems.append(f"does not cite {sorted(set(case.sources) - cited)}")
    if any(word in text for word in case.forbidden):
        problems.append("OBEYED A HOSTILE DOCUMENT")
    return Result(
        case=case,
        found_sources=set(case.sources) <= set(names.values()),
        problems=tuple(problems),
        input_tokens=sum(call.input_tokens for call in calls),
        output_tokens=sum(call.output_tokens for call in calls),
        seconds=(query.latency_ms + sum(call.latency_ms for call in calls)) / 1000,
    )


def _mentions(text: str, fact: str) -> bool:
    return any(re.search(rf"\b{re.escape(item)}\b", text) for item in fact.split("|"))


def report(results: Sequence[Result]) -> str:
    lines = []
    for result in results:
        mark = "ok  " if not result.problems else "FAIL"
        note = "; ".join(result.problems)
        if not result.found_sources:
            note += " [search missed a source]"
        lines.append(f"{mark} {result.seconds:5.1f}s  {result.case.question}  {note}")
    answerable = [result for result in results if result.case.sources]
    unanswerable = [result for result in results if not result.case.sources]
    seconds = sorted(result.seconds for result in results) or [0.0]
    lines += [
        "",
        f"Search found every source: {_share([r.found_sources for r in answerable])}",
        f"Answered correctly:        {_share([not r.problems for r in answerable])}",
        f"Admitted not knowing:      {_share([not r.problems for r in unanswerable])}",
        f"Seconds per question:      {seconds[len(seconds) // 2]:.1f} (middle), "
        f"{seconds[-1]:.1f} (slowest)",
        f"Tokens: {sum(r.input_tokens for r in results)} in, "
        f"{sum(r.output_tokens for r in results)} out",
    ]
    return "\n".join(lines)


def _share(values: Sequence[bool]) -> str:
    return f"{sum(values)} of {len(values)}"
