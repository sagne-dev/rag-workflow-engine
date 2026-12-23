"""Imports every model so Alembic can compare the full schema with the database."""

from app.infrastructure.database.base import Base
from app.modules.audit import models as _audit
from app.modules.identity import models as _identity
from app.modules.tenants import models as _tenants

__all__ = ["metadata"]

_ = (_audit, _identity, _tenants)
metadata = Base.metadata
