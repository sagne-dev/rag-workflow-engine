"""A chat model whose replies are decided by the test."""

import json
from collections.abc import Callable, Iterable
from typing import Any

from app.modules.llm.chat import ChatResult, ReplyFormat

type Reply = dict[str, Any] | Exception


class ScriptedChat:
    """A reply can be a function, to make something happen while the model is thinking."""

    name = "scripted"
    model = "scripted-v1"

    def __init__(self, replies: Iterable[Reply | Callable[[], Reply]]) -> None:
        self._replies = iter(replies)
        self.prompts: list[dict[str, Any]] = []
        self.instructions: list[str] = []

    def ask[T: ReplyFormat](
        self, *, instructions: str, prompt: str, reply_format: type[T]
    ) -> ChatResult[T]:
        self.instructions.append(instructions)
        self.prompts.append(json.loads(prompt))
        reply = next(self._replies)
        if callable(reply):
            reply = reply()
        if isinstance(reply, Exception):
            raise reply
        return ChatResult(reply_format.model_validate(reply), input_tokens=10, output_tokens=5)


def statement(text: str, *citations: tuple[str, str]) -> dict[str, Any]:
    return {
        "text": text,
        "citations": [{"source": source, "quote": quote} for source, quote in citations],
    }


def answer(*statements: dict[str, Any]) -> dict[str, Any]:
    return {"statements": list(statements)}
