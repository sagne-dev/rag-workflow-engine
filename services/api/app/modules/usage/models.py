"""What each organization consumed from AI providers, and how much it may spend."""

from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.base import Base, CreatedAt, UpdatedAt, UuidPk


class UsageRecord(Base):
    __tablename__ = "usage_records"
    __table_args__ = (Index(None, "tenant_id", "created_at"), Index(None, "created_at"))

    id: Mapped[UuidPk]
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"))
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    operation: Mapped[str]
    provider: Mapped[str]
    model: Mapped[str]
    input_tokens: Mapped[int]
    output_tokens: Mapped[int] = mapped_column(default=0)
    latency_ms: Mapped[int]
    # An estimate from the price list at that time. Unset if the price was unknown.
    cost_nano_usd: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[CreatedAt]


class TenantBudget(Base):
    """Only organizations whose budget differs from the default have a row."""

    __tablename__ = "tenant_budgets"
    __table_args__ = (CheckConstraint("monthly_nano_usd >= 0", name="not_negative"),)

    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("tenants.id"), primary_key=True)
    monthly_nano_usd: Mapped[int] = mapped_column(BigInteger)
    updated_at: Mapped[UpdatedAt]
