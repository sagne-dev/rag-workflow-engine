"""Chooses AI providers from the settings."""

from app.core.config import Settings
from app.infrastructure.providers.fake_embeddings import FakeEmbeddings
from app.modules.llm.embeddings import EmbeddingProvider


def build_embeddings(settings: Settings) -> EmbeddingProvider:
    return FakeEmbeddings()
