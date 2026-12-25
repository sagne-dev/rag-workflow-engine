"""The real adapters against simulated HTTP replies. No network, no key."""

import json
from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from anthropic import Anthropic
from openai import OpenAI
from pydantic import SecretStr

from app.infrastructure.providers.anthropic_chat import AnthropicChat
from app.infrastructure.providers.gemini_chat import GeminiChat
from app.infrastructure.providers.gemini_client import GeminiClient
from app.infrastructure.providers.openai_chat import OpenAIChat
from app.modules.llm.chat import (
    ChatLimitReachedError,
    ChatProvider,
    ChatReplyUnusableError,
    ChatUnavailableError,
    ReplyFormat,
)

type Handler = Callable[[httpx2.Request], httpx2.Response]


class Greeting(ReplyFormat):
    words: list[str]


def _openai(handler: Handler) -> ChatProvider:
    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    return OpenAIChat(
        OpenAI(api_key="test", http_client=client, max_retries=0), model="m", effort="low"
    )


def _anthropic(handler: Handler) -> ChatProvider:
    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    return AnthropicChat(
        Anthropic(api_key="test", http_client=client, max_retries=0), model="m", effort="low"
    )


def _gemini(handler: Handler) -> ChatProvider:
    client = GeminiClient(
        SecretStr("test"),
        timeout=1,
        max_retries=0,
        max_pause=0,
        transport=httpx2.MockTransport(handler),
    )
    return GeminiChat(client, model="m", effort="low")


def _openai_body(text: str, end: str = "completed") -> dict[str, Any]:
    content = {"type": "output_text", "text": text, "annotations": []}
    if end == "refused":
        content = {"type": "refusal", "refusal": text}
    return {
        "id": "r",
        "object": "response",
        "created_at": 0,
        "model": "m",
        "status": "completed" if end == "refused" else end,
        "output": [
            {
                "type": "message",
                "id": "x",
                "role": "assistant",
                "status": "completed",
                "content": [content],
            }
        ],
        "usage": {"input_tokens": 7, "output_tokens": 3, "total_tokens": 10},
    }


def _anthropic_body(text: str, end: str = "end_turn") -> dict[str, Any]:
    return {
        "id": "r",
        "type": "message",
        "role": "assistant",
        "model": "m",
        "stop_reason": end,
        "content": [
            {"type": "thinking", "thinking": "", "signature": "s"},
            {"type": "text", "text": text},
        ],
        "usage": {"input_tokens": 7, "output_tokens": 3},
    }


def _gemini_body(text: str, end: str = "STOP") -> dict[str, Any]:
    parts = [{"text": "Hm.", "thought": True}, {"text": text, "thoughtSignature": "s"}]
    return {
        "candidates": [{"content": {"parts": parts, "role": "model"}, "finishReason": end}],
        "usageMetadata": {
            "promptTokenCount": 7,
            "candidatesTokenCount": 1,
            "thoughtsTokenCount": 2,
            "totalTokenCount": 10,
        },
    }


def _ask(provider: ChatProvider) -> tuple[list[str], int, int]:
    result = provider.ask(instructions="Rules", prompt="Hello", reply_format=Greeting)
    return result.reply.words, result.input_tokens, result.output_tokens


def _check_schema(schema: dict[str, Any]) -> None:
    assert schema["additionalProperties"] is False
    assert schema["required"] == ["words"]


def test_openai_request_and_reply() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        assert request.url.path == "/v1/responses"
        assert (body["model"], body["instructions"], body["input"]) == ("m", "Rules", "Hello")
        assert body["store"] is False
        assert body["reasoning"] == {"effort": "low"}
        assert "tools" not in body
        assert body["text"]["format"]["strict"] is True
        _check_schema(body["text"]["format"]["schema"])
        return httpx2.Response(200, json=_openai_body('{"words": ["hi"]}'))

    assert _ask(_openai(handler)) == (["hi"], 7, 3)


def test_anthropic_request_and_reply() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        assert request.url.path == "/v1/messages"
        assert (body["model"], body["system"]) == ("m", "Rules")
        assert body["messages"] == [{"role": "user", "content": "Hello"}]
        assert body["output_config"]["effort"] == "low"
        assert not {"tools", "temperature", "thinking"} & body.keys()
        _check_schema(body["output_config"]["format"]["schema"])
        return httpx2.Response(200, json=_anthropic_body('{"words": ["hi"]}'))

    assert _ask(_anthropic(handler)) == (["hi"], 7, 3)


def test_gemini_request_and_reply() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        assert str(request.url) == (
            "https://generativelanguage.googleapis.com/v1beta/models/m:generateContent"
        )
        assert request.headers["x-goog-api-key"] == "test"
        assert body["systemInstruction"] == {"parts": [{"text": "Rules"}]}
        assert body["contents"] == [{"role": "user", "parts": [{"text": "Hello"}]}]
        assert "tools" not in body
        config = body["generationConfig"]
        assert config["thinkingConfig"] == {"thinkingLevel": "LOW"}
        assert config["responseMimeType"] == "application/json"
        _check_schema(config["responseJsonSchema"])
        return httpx2.Response(200, json=_gemini_body('{"words": ["hi"]}'))

    assert _ask(_gemini(handler)) == (["hi"], 7, 3)


def test_a_blocked_gemini_question_is_a_refusal() -> None:
    body = {"promptFeedback": {"blockReason": "SAFETY"}, "usageMetadata": {"promptTokenCount": 7}}
    with pytest.raises(ChatReplyUnusableError) as error:
        _ask(_gemini(lambda _: httpx2.Response(200, json=body)))
    assert (error.value.reason, error.value.input_tokens) == ("refused", 7)


@pytest.mark.parametrize("content", [b"<html>", b"[]", b'{"candidates": "secret"}'])
def test_a_strange_gemini_reply_means_unavailable(content: bytes) -> None:
    with pytest.raises(ChatUnavailableError) as error:
        _ask(_gemini(lambda _: httpx2.Response(200, content=content)))
    assert "secret" not in str(error.value)


def test_a_reached_gemini_limit_is_named() -> None:
    with pytest.raises(ChatLimitReachedError):
        _ask(_gemini(lambda _: httpx2.Response(429, json={})))


@pytest.mark.parametrize(
    ("make", "body", "reason"),
    [
        (_openai, _openai_body("No.", "refused"), "refused"),
        (_openai, _openai_body('{"words": ["h', "incomplete"), "cut_off"),
        (_openai, _openai_body('{"words": "secret"}'), "invalid"),
        (_openai, _openai_body('{"words": [], "extra": 1}'), "invalid"),
        (_anthropic, _anthropic_body("No.", "refusal"), "refused"),
        (_anthropic, _anthropic_body('{"words": ["h', "max_tokens"), "cut_off"),
        (_anthropic, _anthropic_body('{"words": "secret"}'), "invalid"),
        (
            _anthropic,
            _anthropic_body('{"words": ["hi"]}', "schema_enforcement_failed"),
            "invalid",
        ),
        (_gemini, _gemini_body("", "SAFETY"), "refused"),
        (_gemini, _gemini_body('{"words": ["h', "MAX_TOKENS"), "cut_off"),
        (_gemini, _gemini_body('{"words": "secret"}'), "invalid"),
        (_gemini, _gemini_body('{"words": ["hi"]}', "OTHER"), "invalid"),
    ],
)
def test_unusable_replies_are_named_and_still_counted(
    make: Callable[[Handler], ChatProvider], body: dict[str, Any], reason: str
) -> None:
    with pytest.raises(ChatReplyUnusableError) as error:
        _ask(make(lambda _: httpx2.Response(200, json=body)))
    assert (error.value.reason, error.value.input_tokens, error.value.output_tokens) == (
        reason,
        7,
        3,
    )
    assert "secret" not in str(error.value)
    assert error.value.__suppress_context__ or error.value.__context__ is None


@pytest.mark.parametrize("make", [_openai, _anthropic, _gemini])
@pytest.mark.parametrize("status", [400, 401, 404, 429, 500, 529])
def test_errors_mean_unavailable(make: Callable[[Handler], ChatProvider], status: int) -> None:
    reply = httpx2.Response(status, json={"error": {"type": "x", "message": "x"}})
    with pytest.raises(ChatUnavailableError):
        _ask(make(lambda _: reply))


def test_a_failed_openai_response_means_unavailable() -> None:
    body = _openai_body("", "failed")
    with pytest.raises(ChatUnavailableError):
        _ask(_openai(lambda _: httpx2.Response(200, json=body)))


@pytest.mark.parametrize("make", [_openai, _anthropic, _gemini])
def test_timeouts_mean_unavailable(make: Callable[[Handler], ChatProvider]) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("slow", request=request)

    with pytest.raises(ChatUnavailableError):
        _ask(make(handler))
