"""What the application needs from a chat model, whoever supplies it."""

from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict

# Covers the model's reasoning as well as its reply.
MAX_OUTPUT_TOKENS = 16_000

type Effort = Literal["low", "medium", "high"]


class ReplyFormat(BaseModel):
    """Base for structured replies.

    Providers need a closed schema in which every field is required, so subclasses
    must not give fields a default.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)


@dataclass(frozen=True, slots=True)
class ChatResult[T: ReplyFormat]:
    reply: T
    input_tokens: int
    output_tokens: int


class ChatProvider(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def model(self) -> str: ...

    def ask[T: ReplyFormat](
        self, *, instructions: str, prompt: str, reply_format: type[T]
    ) -> ChatResult[T]:
        """Ask once. The model gets no tools, so its reply is the only thing it can do."""
        ...


class ChatUnavailableError(Exception):
    """No reply: timeout, rate limit, outage, or a wrong key or model."""


class ChatLimitReachedError(ChatUnavailableError):
    """The provider accepts no more requests for now."""


class ChatReplyUnusableError(Exception):
    """The provider replied, and charged for it, but not with what was asked for."""

    def __init__(
        self,
        reason: Literal["refused", "cut_off", "invalid"],
        *,
        input_tokens: int,
        output_tokens: int,
    ) -> None:
        super().__init__(reason)
        self.reason = reason
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
