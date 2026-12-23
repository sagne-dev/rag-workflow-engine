"""Chooses AI providers from the settings."""

from anthropic import Anthropic
from openai import OpenAI

from app.core.config import Settings
from app.infrastructure.providers.anthropic_chat import AnthropicChat
from app.infrastructure.providers.fake_chat import FakeChat
from app.infrastructure.providers.fake_embeddings import FakeEmbeddings
from app.infrastructure.providers.openai_chat import OpenAIChat
from app.infrastructure.providers.openai_embeddings import OpenAIEmbeddings
from app.modules.llm.chat import ChatProvider
from app.modules.llm.embeddings import EmbeddingProvider

_DEFAULT_OPENAI_CHAT_MODEL = "gpt-6.1-terra"


def build_embeddings(
    settings: Settings, *, timeout: float = 30, max_retries: int = 2
) -> EmbeddingProvider:
    if settings.embedding_provider == "openai" and settings.openai_api_key is not None:
        key = settings.openai_api_key.get_secret_value()
        return OpenAIEmbeddings(OpenAI(api_key=key, timeout=timeout, max_retries=max_retries))
    return FakeEmbeddings()


def build_chat(settings: Settings, *, timeout: float = 60, max_retries: int = 1) -> ChatProvider:
    effort = settings.chat_effort
    if settings.chat_provider == "openai" and settings.openai_api_key is not None:
        key = settings.openai_api_key.get_secret_value()
        return OpenAIChat(
            OpenAI(api_key=key, timeout=timeout, max_retries=max_retries),
            model=settings.chat_model or _DEFAULT_OPENAI_CHAT_MODEL,
            effort=effort,
        )
    if (
        settings.chat_provider == "anthropic"
        and settings.anthropic_api_key is not None
        and settings.chat_model is not None
    ):
        key = settings.anthropic_api_key.get_secret_value()
        return AnthropicChat(
            Anthropic(api_key=key, timeout=timeout, max_retries=max_retries),
            model=settings.chat_model,
            effort=effort,
        )
    return FakeChat()
