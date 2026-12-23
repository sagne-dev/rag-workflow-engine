"""Chooses AI providers from the settings."""

from openai import OpenAI

from app.core.config import Settings
from app.infrastructure.providers.fake_embeddings import FakeEmbeddings
from app.infrastructure.providers.openai_embeddings import OpenAIEmbeddings
from app.modules.llm.embeddings import EmbeddingProvider


def build_embeddings(settings: Settings) -> EmbeddingProvider:
    if settings.embedding_provider == "openai" and settings.openai_api_key is not None:
        key = settings.openai_api_key.get_secret_value()
        return OpenAIEmbeddings(OpenAI(api_key=key, timeout=30, max_retries=2))
    return FakeEmbeddings()
