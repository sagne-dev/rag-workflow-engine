FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_HTTP_TIMEOUT=600 PYTHONUNBUFFERED=1 PATH="/srv/api/.venv/bin:$PATH"
WORKDIR /srv/api

COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev

COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app

# A new named volume copies the owner of the directory it is mounted on.
# The fixed number keeps the files readable after an update or restore.
RUN useradd --system --uid 999 --no-create-home app \
    && install --directory --owner=app --mode=700 /data/uploads
USER app

EXPOSE 8000
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
