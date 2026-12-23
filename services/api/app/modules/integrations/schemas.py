"""Request and response shapes for connections. No response ever contains a token."""

import re
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr

from app.modules.integrations.models import Provider

_REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}")
_FINE_GRAINED_TOKEN = re.compile(r"github_pat_[A-Za-z0-9_]{20,244}")


def _check_repository(value: str) -> str:
    """Becomes part of an address, so nothing else may pass."""
    if not _REPOSITORY.fullmatch(value) or value.partition("/")[2] in (".", ".."):
        raise ValueError("Write the repository as owner/name.")
    return value


def _check_token(value: SecretStr) -> SecretStr:
    """Older tokens open every repository of a person, so they are refused."""
    if not _FINE_GRAINED_TOKEN.fullmatch(value.get_secret_value()):
        raise ValueError("Use a fine-grained token. It starts with github_pat_.")
    return value


Token = Annotated[SecretStr, AfterValidator(_check_token)]


class FakeConnection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: Literal["fake"]


class GitHubConnection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: Literal["github"]
    repository: Annotated[str, AfterValidator(_check_repository)]
    token: Token


NewConnection = Annotated[FakeConnection | GitHubConnection, Field(discriminator="provider")]


class TokenReplacement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: Token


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
