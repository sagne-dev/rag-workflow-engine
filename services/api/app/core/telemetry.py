"""Metrics for the operator, sent with OpenTelemetry when an address is configured.

Only numbers leave the platform. Each belongs to a kind of event, never to a person, an
organization or a document, and nobody's words are part of it. There are no traces,
because those would carry addresses and IDs.
"""

from collections.abc import Callable, MutableMapping
from typing import Any

from fastapi.telemetry import TelemetryConfig
from opentelemetry import metrics
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.metrics.view import View
from opentelemetry.sdk.resources import Resource
from opentelemetry.util.re import parse_env_headers

from app.core.config import Settings

# Everything else is dropped before sending, whoever adds it.
_ALLOWED_ATTRIBUTES = {
    "http.request.method",
    "http.response.status_code",
    "http.route",  # The pattern, such as /documents/{document_id}, without the ID.
    "error.type",
    "kind",
    "outcome",
    "operation",
    "provider",
    "model",
}

# Before a provider is configured, these do nothing.
_meter = metrics.get_meter("app")
_jobs = _meter.create_counter("app.jobs", description="Finished attempts at background jobs")
_ai_calls = _meter.create_counter("app.ai.calls")
_ai_cost = _meter.create_counter("app.ai.cost", unit="USD", description="Estimated")
_ai_duration = _meter.create_histogram(
    "app.ai.duration",
    unit="s",
    explicit_bucket_boundaries_advisory=[0.25, 0.5, 1, 2, 5, 10, 20, 40, 60, 120],
)


def start_telemetry(settings: Settings, process: str) -> Callable[[], None]:
    """Begin sending metrics each minute. Returns what sends the rest and stops."""
    if settings.otel_exporter_otlp_endpoint is None:
        return lambda: None
    headers = settings.otel_exporter_otlp_headers
    exporter = OTLPMetricExporter(
        endpoint=f"{settings.otel_exporter_otlp_endpoint.rstrip('/')}/v1/metrics",
        headers=parse_env_headers(headers.get_secret_value(), liberal=True) if headers else None,
        timeout=10,
    )
    provider = MeterProvider(
        metric_readers=[PeriodicExportingMetricReader(exporter)],
        resource=Resource.create(
            {
                "service.name": f"{settings.app_name}-{process}",
                "deployment.environment.name": settings.app_env.value,
            }
        ),
        views=[View(instrument_name="*", attribute_keys=_ALLOWED_ATTRIBUTES)],
    )
    metrics.set_meter_provider(provider)
    return provider.shutdown


def request_telemetry(settings: Settings, health_path: str) -> TelemetryConfig:
    """FastAPI's own measurements: duration and status of each kind of request."""

    def is_health_check(scope: MutableMapping[str, Any]) -> bool:
        return str(scope["path"]).startswith(health_path)

    return {
        "metrics": settings.otel_exporter_otlp_endpoint is not None,
        "tracing": False,
        "operation_spans": False,
        "logs": False,  # These would include the messages of errors.
        "auto_configure": False,
        "exclude": is_health_check,
    }


def count_job(kind: str, outcome: str) -> None:
    _jobs.add(1, {"kind": kind, "outcome": outcome})


def count_ai_call(
    *, operation: str, provider: str, model: str, seconds: float, cost_usd: float
) -> None:
    attributes = {"operation": operation, "provider": provider, "model": model}
    _ai_calls.add(1, attributes)
    _ai_cost.add(cost_usd, attributes)
    _ai_duration.record(seconds, attributes)
