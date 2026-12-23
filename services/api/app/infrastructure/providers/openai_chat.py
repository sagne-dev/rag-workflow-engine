"""Chat models from OpenAI."""

import openai
from pydantic import ValidationError

from app.modules.llm.chat import (
    MAX_OUTPUT_TOKENS,
    ChatReplyUnusableError,
    ChatResult,
    ChatUnavailableError,
    Effort,
    ReplyFormat,
)


class OpenAIChat:
    name = "openai"

    def __init__(self, client: openai.OpenAI, *, model: str, effort: Effort) -> None:
        self._client = client
        self.model = model
        self._effort = effort

    def ask[T: ReplyFormat](
        self, *, instructions: str, prompt: str, reply_format: type[T]
    ) -> ChatResult[T]:
        try:
            response = self._client.responses.create(
                model=self.model,
                instructions=instructions,
                input=prompt,
                text={
                    "format": {
                        "type": "json_schema",
                        "name": reply_format.__name__,
                        "schema": reply_format.model_json_schema(),
                        "strict": True,
                    }
                },
                reasoning={"effort": self._effort},
                max_output_tokens=MAX_OUTPUT_TOKENS,
                store=False,
            )
        except openai.OpenAIError as exc:
            raise ChatUnavailableError from exc
        if response.status not in ("completed", "incomplete"):
            raise ChatUnavailableError

        input_tokens = response.usage.input_tokens if response.usage else 0
        output_tokens = response.usage.output_tokens if response.usage else 0
        refused = any(
            content.type == "refusal"
            for item in response.output
            if item.type == "message"
            for content in item.content
        )
        if refused:
            raise ChatReplyUnusableError(
                "refused", input_tokens=input_tokens, output_tokens=output_tokens
            )
        if response.status == "incomplete":
            raise ChatReplyUnusableError(
                "cut_off", input_tokens=input_tokens, output_tokens=output_tokens
            )
        try:
            reply = reply_format.model_validate_json(response.output_text)
        except ValidationError:
            # Not chained: the message quotes the reply, which must stay out of logs.
            raise ChatReplyUnusableError(
                "invalid", input_tokens=input_tokens, output_tokens=output_tokens
            ) from None
        return ChatResult(reply, input_tokens, output_tokens)
