"""Chat models from Google."""

from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError
from pydantic.alias_generators import to_camel

from app.infrastructure.providers.gemini_client import (
    GeminiClient,
    GeminiLimitError,
    GeminiRejectedError,
    GeminiUnavailableError,
)
from app.modules.llm.chat import (
    MAX_OUTPUT_TOKENS,
    ChatLimitReachedError,
    ChatReplyUnusableError,
    ChatResult,
    ChatUnavailableError,
    Effort,
    ReplyFormat,
)

_REFUSALS = {"SAFETY", "RECITATION", "LANGUAGE", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII"}


class GeminiChat:
    name = "gemini"

    def __init__(self, client: GeminiClient, *, model: str, effort: Effort) -> None:
        self._client = client
        self.model = model
        self._effort = effort

    def ask[T: ReplyFormat](
        self, *, instructions: str, prompt: str, reply_format: type[T]
    ) -> ChatResult[T]:
        body = {
            "systemInstruction": {"parts": [{"text": instructions}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": reply_format.model_json_schema(),
                "maxOutputTokens": MAX_OUTPUT_TOKENS,
                "thinkingConfig": {"thinkingLevel": self._effort.upper()},
            },
        }
        try:
            response = _Response.model_validate(
                self._client.call(self.model, "generateContent", body)
            )
        except GeminiLimitError as exc:
            raise ChatLimitReachedError from exc
        except (GeminiUnavailableError, GeminiRejectedError) as exc:
            raise ChatUnavailableError from exc
        except ValidationError:
            raise ChatUnavailableError from None  # The message quotes the reply.

        usage = response.usage_metadata
        input_tokens = usage.prompt_token_count
        output_tokens = usage.candidates_token_count + usage.thoughts_token_count
        problem = response.problem()
        if problem is None:
            try:
                reply = reply_format.model_validate_json(response.text())
                return ChatResult(reply, input_tokens, output_tokens)
            except ValidationError:
                problem = "invalid"
        # Outside `except`: that message quotes the reply, which must stay out of logs.
        raise ChatReplyUnusableError(
            problem, input_tokens=input_tokens, output_tokens=output_tokens
        )


class _GoogleModel(BaseModel, alias_generator=to_camel):
    """Fields that are zero or empty are missing in Google's replies."""


class _Part(_GoogleModel):
    text: str = ""
    thought: bool = False


class _Content(_GoogleModel):
    parts: list[_Part] = []


class _Candidate(_GoogleModel):
    content: _Content = Field(default_factory=_Content)
    finish_reason: str = ""


class _Usage(_GoogleModel):
    prompt_token_count: int = 0
    candidates_token_count: int = 0
    thoughts_token_count: int = 0


class _Response(_GoogleModel):
    candidates: list[_Candidate] = []
    prompt_feedback: dict[str, Any] = {}
    usage_metadata: _Usage = Field(default_factory=_Usage)

    def problem(self) -> Literal["refused", "cut_off", "invalid"] | None:
        if not self.candidates:
            return "refused" if self.prompt_feedback.get("blockReason") else "invalid"
        reason = self.candidates[0].finish_reason
        if reason == "STOP":
            return None
        if reason == "MAX_TOKENS":
            return "cut_off"
        return "refused" if reason in _REFUSALS else "invalid"

    def text(self) -> str:
        return "".join(part.text for part in self.candidates[0].content.parts if not part.thought)
