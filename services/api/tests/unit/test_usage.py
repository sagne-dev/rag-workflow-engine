from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.commands.budgets import main
from app.infrastructure.providers.factory import UnknownPriceError, build_budget, build_chat
from app.modules.usage.budget import month_start, next_month
from app.modules.usage.prices import price_of, to_nano, to_usd
from tests.unit.conftest import SettingsFactory

PRODUCTION = {
    "app_env": "production",
    "web_origin": "https://app.example.com",
    "embedding_provider": "openai",
    "chat_provider": "anthropic",
    "chat_model": "claude-sonnet-5-6",
    "openai_api_key": "s3cret",
    "anthropic_api_key": "s3cret",
    "total_monthly_budget_usd": "50",
}


def test_costs_match_the_price_list() -> None:
    chat = price_of("anthropic", "claude-sonnet-5-6")
    assert chat is not None
    assert to_usd(chat.cost(1_000_000, 0)) == 2
    assert to_usd(chat.cost(0, 1_000_000)) == 10
    embedding = price_of("openai", "text-embedding-3-small")
    assert embedding is not None
    assert to_usd(embedding.cost(1_000_000, 0)) == 0.02
    assert embedding.cost(1, 0) > 0, "Even the smallest use must count."


def test_only_fakes_and_gemini_are_free() -> None:
    for provider in ("fake", "gemini"):
        price = price_of(provider, "anything")
        assert price is not None
        assert price.cost(1000, 1000) == 0
    assert price_of("openai", "claude-sonnet-5-6") is None
    assert price_of("scripted", "scripted-v1") is None


def test_months_follow_utc() -> None:
    late = datetime(2026, 12, 31, 23, tzinfo=timezone(timedelta(hours=-3)))
    assert month_start(late) == datetime(2027, 1, 1, tzinfo=UTC)
    assert next_month(datetime(2026, 12, 1, tzinfo=UTC)) == datetime(2027, 1, 1, tzinfo=UTC)
    assert next_month(datetime(2026, 1, 1, tzinfo=UTC)) == datetime(2026, 2, 1, tzinfo=UTC)


def test_production_spends_nothing_until_someone_decides(make_settings: SettingsFactory) -> None:
    assert build_budget(make_settings()).default_nano_usd == to_nano(Decimal(5))
    assert build_budget(make_settings()).total_nano_usd is None
    production = build_budget(make_settings(**PRODUCTION))
    assert production.default_nano_usd == 0
    assert production.total_nano_usd == to_nano(Decimal(50))
    chosen = make_settings(**PRODUCTION, default_monthly_budget_usd="7.50")
    assert build_budget(chosen).default_nano_usd == 7_500_000_000


@pytest.mark.parametrize("total", ["", None])
def test_production_needs_a_total(make_settings: SettingsFactory, total: str | None) -> None:
    with pytest.raises(ValidationError, match="TOTAL_MONTHLY_BUDGET_USD"):
        make_settings(**{**PRODUCTION, "total_monthly_budget_usd": total})


def test_production_refuses_a_model_without_a_price(make_settings: SettingsFactory) -> None:
    build_chat(make_settings(**PRODUCTION))
    unknown = {**PRODUCTION, "chat_model": "claude-unheard-of"}
    with pytest.raises(UnknownPriceError, match="claude-unheard-of"):
        build_chat(make_settings(**unknown))
    build_chat(make_settings(**{**unknown, "app_env": "development"}))


@pytest.mark.parametrize("amount", ["-1", "nan", "inf", "lots", "100001"])
def test_the_command_refuses_odd_amounts(amount: str) -> None:
    with pytest.raises(SystemExit):
        main(["set", "acme", amount])
