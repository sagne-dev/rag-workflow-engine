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
from app.core.middleware import REQUEST_ID_HEADER, RequestContextMiddleware
from app.infrastructure.auth.token_verifier import JwksKeySource, TokenVerifier
from app.infrastructure.database.engine import build_engine, check_database
from app.infrastructure.database.session import Database
from app.infrastructure.queue.redis_client import build_redis, check_redis


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    # Both clients connect lazily, so the app starts while dependencies are down.
    engine = build_engine(settings)
    redis = build_redis(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        engine.dispose()
        redis.close()

    is_production = settings.app_env is Environment.PRODUCTION
    app = FastAPI(
        title=settings.app_name,
        lifespan=lifespan,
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
    app.state.readiness_probes = {
        "database": partial(check_database, engine),
        "redis": partial(check_redis, redis),
    }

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
