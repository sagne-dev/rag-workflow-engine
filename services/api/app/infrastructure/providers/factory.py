"""Chooses AI providers from the settings."""

from anthropic import Anthropic
from openai import OpenAI

from app.core.config import Environment, Settings
from app.infrastructure.providers.anthropic_chat import AnthropicChat
from app.infrastructure.providers.fake_chat import FakeChat
from app.infrastructure.providers.fake_embeddings import FakeEmbeddings
from app.infrastructure.providers.gemini_chat import GeminiChat
from app.infrastructure.providers.gemini_client import GeminiClient
from app.infrastructure.providers.gemini_embeddings import GeminiEmbeddings
from app.infrastructure.providers.openai_chat import OpenAIChat
from app.infrastructure.providers.openai_embeddings import OpenAIEmbeddings
from app.modules.llm.chat import ChatProvider
from app.modules.llm.embeddings import EmbeddingProvider
from app.modules.usage.budget import Budget
from app.modules.usage.prices import price_of, to_nano

_DEFAULT_OPENAI_CHAT_MODEL = "gpt-6.1-terra"
_DEFAULT_GEMINI_CHAT_MODEL = "gemini-3.1-flash-lite"


class UnknownPriceError(Exception):
    """Its use could not be counted, so a budget would not limit it."""


def build_budget(settings: Settings) -> Budget:
    total = settings.total_monthly_budget_usd
    return Budget(
        default_nano_usd=to_nano(settings.tenant_budget_usd),
        total_nano_usd=None if total is None else to_nano(total),
    )


def build_embeddings(
    settings: Settings, *, timeout: float = 30, max_retries: int = 2, max_pause: float = 60
) -> EmbeddingProvider:
    """`max_pause`: how many seconds to wait at most when Gemini's limit is reached."""
    if settings.embedding_provider == "openai" and settings.openai_api_key is not None:
        key = settings.openai_api_key.get_secret_value()
        return OpenAIEmbeddings(OpenAI(api_key=key, timeout=timeout, max_retries=max_retries))
    if settings.embedding_provider == "gemini" and settings.gemini_api_key is not None:
        return GeminiEmbeddings(
            GeminiClient(
                settings.gemini_api_key,
                timeout=timeout,
                max_retries=max_retries,
                max_pause=max_pause,
            )
        )
    return FakeEmbeddings()


def build_chat(
    settings: Settings, *, timeout: float = 60, max_retries: int = 1, max_pause: float = 20
) -> ChatProvider:
    effort = settings.chat_effort
    if settings.chat_provider == "openai" and settings.openai_api_key is not None:
        key = settings.openai_api_key.get_secret_value()
        model = settings.chat_model or _DEFAULT_OPENAI_CHAT_MODEL
        _require_price(settings, "openai", model)
        return OpenAIChat(
            OpenAI(api_key=key, timeout=timeout, max_retries=max_retries),
            model=model,
            effort=effort,
        )
    if (
        settings.chat_provider == "anthropic"
        and settings.anthropic_api_key is not None
        and settings.chat_model is not None
    ):
        key = settings.anthropic_api_key.get_secret_value()
        _require_price(settings, "anthropic", settings.chat_model)
        return AnthropicChat(
            Anthropic(api_key=key, timeout=timeout, max_retries=max_retries),
            model=settings.chat_model,
            effort=effort,
        )
    if settings.chat_provider == "gemini" and settings.gemini_api_key is not None:
        return GeminiChat(
            GeminiClient(
                settings.gemini_api_key,
                timeout=timeout,
                max_retries=max_retries,
                max_pause=max_pause,
            ),
            model=settings.chat_model or _DEFAULT_GEMINI_CHAT_MODEL,
            effort=effort,
        )
    return FakeChat()


def _require_price(settings: Settings, provider: str, model: str) -> None:
    if settings.app_env is Environment.PRODUCTION and price_of(provider, model) is None:
        raise UnknownPriceError(
            f"The price of {provider} model {model} is unknown. Add it to "
            "app/modules/usage/prices.py or choose another CHAT_MODEL."
        )
