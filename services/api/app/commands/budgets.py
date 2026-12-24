"""Shows and sets how much each organization may spend on AI in a month.

For the operator of the server only: it uses the schema owner's database role.

    python -m app.commands.budgets list
    python -m app.commands.budgets set acme 20
    python -m app.commands.budgets reset acme
"""

import argparse
import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy import create_engine, delete, func, pool, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

import app.infrastructure.database.registry  # noqa: F401
from app.core.config import MigrationSettings
from app.modules.tenants.models import Tenant
from app.modules.usage.budget import month_start
from app.modules.usage.models import TenantBudget, UsageRecord
from app.modules.usage.prices import to_nano, to_usd

_MAX_USD = Decimal(100_000)


def _dollars(value: str) -> Decimal:
    try:
        amount = Decimal(value)
    except InvalidOperation:
        raise argparse.ArgumentTypeError("use a number of dollars, such as 20 or 7.50") from None
    if not amount.is_finite() or not 0 <= amount <= _MAX_USD:
        raise argparse.ArgumentTypeError(f"use an amount between 0 and {_MAX_USD}")
    return amount


@contextmanager
def _session() -> Iterator[Session]:
    url = MigrationSettings().migration_database_url.get_secret_value()
    engine = create_engine(url, poolclass=pool.NullPool, connect_args={"connect_timeout": 5})
    with Session(engine) as session, session.begin():
        yield session


def list_budgets(session: Session) -> None:
    spent = (
        select(UsageRecord.tenant_id, func.sum(UsageRecord.cost_nano_usd).label("cost"))
        .where(UsageRecord.created_at >= month_start(datetime.now(UTC)))
        .group_by(UsageRecord.tenant_id)
        .subquery()
    )
    rows = session.execute(
        select(Tenant.slug, TenantBudget.monthly_nano_usd, spent.c.cost)
        .outerjoin(TenantBudget, TenantBudget.tenant_id == Tenant.id)
        .outerjoin(spent, spent.c.tenant_id == Tenant.id)
        .order_by(Tenant.slug)
    )
    print(f"{'organization':<40} {'budget':>12} {'this month':>12}")
    for slug, budget, cost in rows:
        shown = "default" if budget is None else f"${to_usd(budget):.2f}"
        print(f"{slug:<40} {shown:>12} {f'${to_usd(int(cost or 0)):.2f}':>12}")


def set_budget(session: Session, slug: str, amount: Decimal | None) -> bool:
    """`None` returns to the default. False if there is no such organization."""
    tenant_id = session.scalar(select(Tenant.id).where(Tenant.slug == slug))
    if tenant_id is None:
        return False
    if amount is None:
        session.execute(delete(TenantBudget).where(TenantBudget.tenant_id == tenant_id))
        return True
    values = {"monthly_nano_usd": to_nano(amount), "updated_at": func.now()}
    session.execute(
        insert(TenantBudget)
        .values(tenant_id=tenant_id, **values)
        .on_conflict_do_update(index_elements=[TenantBudget.tenant_id], set_=values)
    )
    return True


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="budgets", description="Monthly AI budgets")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="show every organization")
    setting = commands.add_parser("set", help="give an organization its own budget")
    setting.add_argument("organization", help="its short name, as in the web address")
    setting.add_argument("dollars", type=_dollars, help="US dollars for each month")
    resetting = commands.add_parser("reset", help="return an organization to the default")
    resetting.add_argument("organization")
    options = parser.parse_args(arguments)

    with _session() as session:
        if options.command == "list":
            list_budgets(session)
            return 0
        amount = options.dollars if options.command == "set" else None
        if not set_budget(session, options.organization, amount):
            print(f"There is no organization called {options.organization!r}.", file=sys.stderr)
            return 1
    shown = "the default budget" if amount is None else f"${amount} a month"
    print(f"{options.organization} now has {shown}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
