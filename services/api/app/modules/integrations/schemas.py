"""Request and response shapes for connections. No response ever contains a token."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.modules.integrations.models import Provider


class FakeConnection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: Literal["fake"]


class IntegrationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    provider: Provider
    target: str
    created_at: datetime


class IntegrationList(BaseModel):
    items: list[IntegrationResponse]
    # What can be connected on this installation.
    available_providers: list[Provider]
