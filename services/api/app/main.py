"""FastAPI application factory. Run with `uvicorn app.main:create_app --factory`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import Environment, Settings, get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import REQUEST_ID_HEADER, BodyLimitMiddleware, RequestContextMiddleware
from app.core.telemetry import request_telemetry, start_telemetry
from app.infrastructure.auth.token_verifier import JwksKeySource, TokenVerifier
from app.infrastructure.database.engine import build_engine, check_database
from app.infrastructure.database.session import Database
from app.infrastructure.integrations.factory import build_connector
from app.infrastructure.providers.factory import build_budget, build_chat, build_embeddings
from app.infrastructure.queue.celery_factory import create_celery
from app.infrastructure.queue.publisher import CeleryJobPublisher
from app.infrastructure.queue.rate_limit import RateLimiter
from app.infrastructure.queue.redis_client import build_redis, check_redis
from app.infrastructure.storage.local import LocalFileStorage
from app.modules.chat.assistant import Assistant
from app.modules.chat.limits import ChatLimits
from app.modules.documents.upload import DocumentUploader, UploadLimits
from app.modules.integrations.setup import ConnectionSetup
from app.modules.monitoring.gauges import Gauges
from app.modules.retrieval.search import Searcher
from app.modules.usage.reports import UsageReports
from app.modules.workflows.drafting import Drafter
from app.modules.workflows.limits import WorkflowLimits

_KIB = 1024
_MIB = 1024 * _KIB


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    stop_telemetry = start_telemetry(settings, "api")

    # Both clients connect lazily, so the app starts while dependencies are down.
    engine = build_engine(settings)
    redis = build_redis(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        stop_telemetry()
        engine.dispose()
        redis.close()

    is_production = settings.app_env is Environment.PRODUCTION
    app = FastAPI(
        title=settings.app_name,
        lifespan=lifespan,
        telemetry=request_telemetry(settings, f"{api_router.prefix}/health"),
        docs_url=None if is_production else "/docs",
        redoc_url=None,
        openapi_url=None if is_production else "/openapi.json",
    )
    app.state.database = Database(engine)
    app.state.token_verifier = TokenVerifier(
        issuer=settings.auth_issuer_url,
        audience=settings.auth_audience,
        keys=JwksKeySource(settings.auth_jwks_url),
    )
    max_upload_bytes = settings.max_upload_size_mb * _MIB
    limiter = RateLimiter(redis)
    budget = app.state.budget = build_budget(settings)
    upload_limits = UploadLimits(
        max_bytes=max_upload_bytes,
        per_minute_per_user=settings.uploads_per_minute_per_user,
        per_minute_per_tenant=settings.uploads_per_minute_per_tenant,
        documents_per_tenant=settings.max_documents_per_tenant,
        bytes_per_tenant=settings.max_storage_mb_per_tenant * _MIB,
    )
    app.state.document_uploader = DocumentUploader(
        storage=LocalFileStorage(settings.local_storage_path),
        limiter=limiter,
        limits=upload_limits,
        budget=budget,
    )
    if settings.otel_exporter_otlp_endpoint is not None:
        # OpenTelemetry keeps only the first gauge of each name in a process.
        Gauges(app.state.database, budget, settings.local_storage_path).register()
    app.state.usage_reports = UsageReports(budget, upload_limits)
    # Someone is waiting for this one, so it gives up sooner than the worker does.
    app.state.searcher = Searcher(
        build_embeddings(settings, timeout=10, max_retries=1, max_pause=10)
    )
    app.state.chat_limits = ChatLimits(
        limiter=limiter,
        max_question_chars=settings.max_question_chars,
        searches_per_minute_per_user=settings.searches_per_minute_per_user,
        questions_per_minute_per_user=settings.questions_per_minute_per_user,
        questions_per_day_per_tenant=settings.questions_per_day_per_tenant,
    )
    app.state.assistant = Assistant(
        chat=build_chat(settings),
        searcher=app.state.searcher,
        limits=app.state.chat_limits,
        budget=budget,
    )
    app.state.drafter = Drafter(
        app.state.assistant.chat, app.state.chat_limits, app.state.assistant.slots, budget
    )
    app.state.workflow_limits = WorkflowLimits(
        limiter=limiter, requests_per_minute_per_user=settings.requests_per_minute_per_user
    )
    app.state.connection_setup = ConnectionSetup(build_connector(settings), limiter)
    app.state.job_publisher = CeleryJobPublisher(create_celery(settings))
    app.state.readiness_probes = {
        "database": partial(check_database, engine),
        "redis": partial(check_redis, redis),
    }

    app.add_middleware(
        BodyLimitMiddleware,
        default=256 * _KIB,
        # Allows for the multipart headers around the file.
        by_path={f"{api_router.prefix}/documents": max_upload_bytes + 16 * _KIB},
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.web_origin],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", REQUEST_ID_HEADER],
        expose_headers=[REQUEST_ID_HEADER],
    )
    # Added last so it is outermost and covers CORS responses too.
    app.add_middleware(RequestContextMiddleware)

    register_error_handlers(app)
    app.include_router(api_router)
    return app
