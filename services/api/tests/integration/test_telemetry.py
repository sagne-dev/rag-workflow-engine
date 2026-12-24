"""What leaves the platform as metrics, seen from the receiving end."""

from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest
from fastapi.testclient import TestClient
from opentelemetry import metrics
from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import (
    ExportMetricsServiceRequest,
)
from opentelemetry.sdk.metrics import MeterProvider

from app.core.config import Settings
from app.core.telemetry import count_job
from app.infrastructure.database.session import Database
from app.main import create_app
from tests.api_client import ApiUser
from tests.library import open_library
from tests.tokens import make_verifier

pytestmark = pytest.mark.integration

type Received = list[tuple[str, str | None, bytes]]


@pytest.fixture
def receiver() -> Iterator[tuple[str, Received]]:
    received: Received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            received.append((self.path, self.headers["Authorization"], body))
            self.send_response(200)
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", received
    server.shutdown()
    server.server_close()


# One test only: a process can configure its metrics just once.
def test_only_numbers_leave_the_platform(
    database: Database, test_settings: Settings, receiver: tuple[str, Received]
) -> None:
    address, received = receiver
    settings = Settings.model_validate(
        test_settings.model_dump()
        | {
            "otel_exporter_otlp_endpoint": address,
            "otel_exporter_otlp_headers": "Authorization=Basic secret-key",
            "total_monthly_budget_usd": 100,
        }
    )
    app = create_app(settings)
    app.state.token_verifier = make_verifier()
    with TestClient(app) as client:
        owner = ApiUser(client, "owner")
        library = open_library(database, settings, owner, "private-company")
        document_id = library.add("private-file.txt", "The private vault opens at nine.")
        question = {"question": "When does the private vault open?"}
        asked = owner.call("POST", library.tenant_id, "/chat/query", json=question)
        assert asked.status_code == 200, asked.text
        owner.call("GET", library.tenant_id, f"/documents/{document_id}?note=private-query")
        client.get("/api/v1/private-path")
        client.get("/api/v1/health/live")
        count_job("index", "done")
        # Even a mistake in the code does not send more than the allowed kinds of facts.
        careless = metrics.get_meter("app").create_counter("app.careless")
        careless.add(1, {"kind": "test", "question": "private question"})
        provider = metrics.get_meter_provider()
        assert isinstance(provider, MeterProvider)
        assert provider.force_flush()

    assert received
    assert {(path, key) for path, key, _ in received} == {("/v1/metrics", "Basic secret-key")}
    everything = b"".join(body for _, _, body in received)
    for secret in ("private", document_id, library.tenant_id, owner.id, "eyJ", "vault"):
        assert secret.encode() not in everything

    names, routes, attributes = set(), set(), set()
    for _, _, body in received:
        for resource in ExportMetricsServiceRequest.FromString(body).resource_metrics:
            for metric in (item for scope in resource.scope_metrics for item in scope.metrics):
                names.add(metric.name)
                data = getattr(metric, metric.WhichOneof("data"))
                for pair in (pair for point in data.data_points for pair in point.attributes):
                    attributes.add(pair.key)
                    if pair.key == "http.route":
                        routes.add(pair.value.string_value)
    assert names >= {
        "http.server.request.duration",
        "app.ai.calls",
        "app.ai.cost",
        "app.ai.duration",
        "app.ai.budget.used",
        "app.disk.used",
        "app.jobs",
        "app.jobs.due",
        "app.jobs.oldest_wait",
        "app.careless",
    }
    assert "question" not in attributes
    assert "/api/v1/documents/{document_id}" in routes
    assert not any("health" in route for route in routes)
