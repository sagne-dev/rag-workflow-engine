"""An organization whose documents are indexed without a running worker."""

from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import select

from app.core.config import Settings
from app.infrastructure.database.session import Database, set_tenant_context
from app.infrastructure.providers.factory import build_budget
from app.infrastructure.providers.fake_embeddings import FakeEmbeddings
from app.infrastructure.storage.local import LocalFileStorage
from app.modules.ingestion.pipeline import IngestionPipeline
from app.modules.llm.embeddings import EmbeddingProvider
from app.modules.usage.models import UsageRecord
from tests.api_client import ApiUser


@dataclass
class Library:
    database: Database
    settings: Settings
    owner: ApiUser
    tenant_id: str
    embedder: EmbeddingProvider = field(default_factory=FakeEmbeddings)

    def add(self, name: str, content: str | bytes) -> str:
        data = content.encode() if isinstance(content, str) else content
        response = self.owner.upload(self.tenant_id, data, name)
        assert response.status_code == 202, response.text
        document_id = str(response.json()["id"])
        self.process(document_id)
        return document_id

    def process(self, document_id: str) -> None:
        """What the worker would do next with this document."""
        storage = LocalFileStorage(self.settings.local_storage_path)
        pipeline = IngestionPipeline(
            self.database, storage, self.embedder, 9, build_budget(self.settings)
        )
        pipeline.process(UUID(self.tenant_id), UUID(document_id))

    def usage(self) -> list[UsageRecord]:
        with self.database.transaction() as session:
            set_tenant_context(session, UUID(self.tenant_id))
            query = select(UsageRecord).order_by(UsageRecord.created_at)
            return list(session.scalars(query))


def open_library(
    database: Database, settings: Settings, owner: ApiUser, slug: str = "acme"
) -> Library:
    return Library(database, settings, owner, owner.create_tenant(slug))
