"""Public liveness and readiness endpoints."""

import logging
from collections.abc import Callable, Mapping
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/health", tags=["health"])

type Probe = Callable[[], None]
type CheckStatus = Literal["ok", "unavailable"]


class LivenessResponse(BaseModel):
    status: Literal["ok"] = "ok"


class ReadinessResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    checks: dict[str, CheckStatus]


def get_probes(request: Request) -> Mapping[str, Probe]:
    probes: Mapping[str, Probe] = request.app.state.readiness_probes
    return probes


def _run(name: str, probe: Probe) -> CheckStatus:
    try:
        probe()
    except Exception as exc:
        # Log the type only: driver messages can include hosts and user names.
        logger.warning(
            "Readiness check failed", extra={"dependency": name, "error_type": type(exc).__name__}
        )
        return "unavailable"
    return "ok"


@router.get("/live")
def live() -> LivenessResponse:
    """The process is running. Deliberately checks no dependencies."""
    return LivenessResponse()


@router.get("/ready", responses={503: {"model": ReadinessResponse}})
def ready(
    response: Response, probes: Annotated[Mapping[str, Probe], Depends(get_probes)]
) -> ReadinessResponse:
    """The process can serve traffic: every dependency answers."""
    checks = {name: _run(name, probe) for name, probe in probes.items()}
    if all(result == "ok" for result in checks.values()):
        return ReadinessResponse(status="ready", checks=checks)
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(status="not_ready", checks=checks)
