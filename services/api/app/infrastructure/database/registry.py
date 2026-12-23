"""Imports every model so Alembic can compare the full schema with the database."""

from app.infrastructure.database.base import Base
from app.modules.audit import models as _audit
from app.modules.chat import models as _chat
from app.modules.documents import models as _documents
from app.modules.identity import models as _identity
from app.modules.ingestion import models as _ingestion
from app.modules.tenants import models as _tenants
from app.modules.usage import models as _usage

__all__ = ["metadata"]

_ = (_audit, _chat, _documents, _identity, _ingestion, _tenants, _usage)
metadata = Base.metadata
