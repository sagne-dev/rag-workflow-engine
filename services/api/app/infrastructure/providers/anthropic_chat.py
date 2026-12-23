"""Chat models from Anthropic."""

import anthropic
from pydantic import ValidationError

from app.modules.llm.chat import (
    MAX_OUTPUT_TOKENS,
    ChatReplyUnusableError,
    ChatResult,
    ChatUnavailableError,
    Effort,
    ReplyFormat,
)


class AnthropicChat:
    name = "anthropic"

    def __init__(self, client: anthropic.Anthropic, *, model: str, effort: Effort) -> None:
        self._client = client
        self.model = model
        self._effort = effort

    def ask[T: ReplyFormat](
        self, *, instructions: str, prompt: str, reply_format: type[T]
    ) -> ChatResult[T]:
        try:
            message = self._client.messages.create(
                model=self.model,
                max_tokens=MAX_OUTPUT_TOKENS,
                system=instructions,
                messages=[{"role": "user", "content": prompt}],
                output_config={
                    "effort": self._effort,
                    "format": {"type": "json_schema", "schema": reply_format.model_json_schema()},
                },
            )
        except anthropic.AnthropicError as exc:
            raise ChatUnavailableError from exc

        input_tokens, output_tokens = message.usage.input_tokens, message.usage.output_tokens
        if message.stop_reason == "refusal":
            raise ChatReplyUnusableError(
                "refused", input_tokens=input_tokens, output_tokens=output_tokens
            )
        if message.stop_reason == "max_tokens":
            raise ChatReplyUnusableError(
                "cut_off", input_tokens=input_tokens, output_tokens=output_tokens
            )
        text = "".join(block.text for block in message.content if block.type == "text")
        try:
            if message.stop_reason != "end_turn":
                raise ValueError(message.stop_reason)
            reply = reply_format.model_validate_json(text)
        except (ValidationError, ValueError):
            # Not chained: the message quotes the reply, which must stay out of logs.
            raise ChatReplyUnusableError(
                "invalid", input_tokens=input_tokens, output_tokens=output_tokens
            ) from None
        return ChatResult(reply, input_tokens, output_tokens)
