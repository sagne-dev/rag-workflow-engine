"""A stand-in for a chat model, for development and tests without an API key.

It repeats the sentence that shares the most words with the question. It understands
nothing, so it is refused in production. It reads the prompts of `app.modules.chat` and
`app.modules.workflows.drafting`.
"""

import json
import re
from typing import Any

from app.modules.llm.chat import ChatResult, ReplyFormat

_MIN_WORD_LENGTH = 4  # Skips most words that say nothing about the subject.


class FakeChat:
    name = "fake"
    model = "repeat-sentence-v1"

    def ask[T: ReplyFormat](
        self, *, instructions: str, prompt: str, reply_format: type[T]
    ) -> ChatResult[T]:
        data = json.loads(prompt)
        reply = reply_format.model_validate(
            _answer(data)
            if "passages" in data
            else _filled_form(data)
            if "text" in data
            else _standalone_question(data)
        )
        return ChatResult(
            reply,
            input_tokens=len(instructions.split()) + len(prompt.split()),
            output_tokens=len(reply.model_dump_json().split()),
        )


def _answer(data: dict[str, Any]) -> dict[str, Any]:
    question = _words(data["question"])
    candidates = [
        (len(question & _words(sentence)), passage["label"], sentence.strip())
        for passage in data["passages"]
        for sentence in re.split(r"(?<=[.!?])\s+|\n{2,}", passage["text"])
    ]
    score, label, sentence = max(candidates, key=lambda item: item[0], default=(0, "", ""))
    if score == 0:
        return {"statements": []}
    return {"statements": [{"text": sentence, "citations": [{"source": label, "quote": sentence}]}]}


def _standalone_question(data: dict[str, Any]) -> dict[str, Any]:
    earlier = [turn["question"] for turn in data["conversation"]]
    return {"question": " ".join([*earlier[-1:], data["question"]])}


def _filled_form(data: dict[str, Any]) -> dict[str, Any]:
    text = data["text"]
    return {
        "title": re.split(r"(?<=[.!?])\s|\n", text)[0][:100],
        "description": text,
        "priority": "high" if "urgent" in text.lower() else "normal",
    }


def _words(text: str) -> set[str]:
    return {word for word in re.findall(r"\w+", text.lower()) if len(word) >= _MIN_WORD_LENGTH}
