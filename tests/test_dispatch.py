import asyncio

import pytest

from onec_demo.dispatch import DispatchAdvice, DispatchFacts, explain
from onec_demo.models import DemoError


@pytest.fixture
def snapshot():
    return DispatchFacts.model_validate(
        {
            "order_number": "42",
            "order_link": "e1cib/data/Документ.ЗаказКлиента?ref=test",
            "warehouse_code": "MAIN",
            "warehouse_name": "Основной",
            "status": "partial",
            "allowed_actions": ["ship_partial", "wait_confirmed_supply"],
            "items": [
                {
                    "sku": "BRK-16",
                    "name": "Автомат",
                    "ordered": 10,
                    "shipped": 0,
                    "remaining": 10,
                    "on_hand": 12,
                    "reserved_for_order": 2,
                    "reserved_for_others": 5,
                    "reserved_at_other_warehouses": 0,
                    "available": 7,
                    "shortage": 3,
                    "incoming": [
                        {
                            "number": "18",
                            "link": "e1cib/data/Документ.ПлановаяПоставка?ref=test",
                            "quantity": 5,
                            "date": "2027-01-15",
                            "confirmed": True,
                        }
                    ],
                    "confirmed_incoming": 5,
                }
            ],
        }
    )


@pytest.mark.parametrize(
    ("advice", "expected_source", "expected_action"),
    [
        ("wait_confirmed_supply", "ollama", "wait_confirmed_supply"),
        ("reserve_and_ship", "rules", "ship_partial"),
        (None, "rules", "ship_partial"),
    ],
)
def test_model_cannot_override_accounting_facts(
    monkeypatch, snapshot, advice, expected_source, expected_action
):
    monkeypatch.setenv("DISPATCH_EXPLAINER", "ollama")

    async def complete(system, user, schema):
        assert schema is DispatchAdvice
        assert "BRK-16" in user
        if advice is None:
            raise DemoError(502, "llm_error", "Test unavailable")
        return DispatchAdvice(action=advice, focus_sku="BRK-16")

    monkeypatch.setattr("onec_demo.dispatch.structured_completion", complete)
    report = asyncio.run(explain(snapshot, "Лучше дождаться всей поставки."))
    assert report.source == expected_source
    assert report.next_action == expected_action
    assert report.facts == snapshot
    assert "Доступно 7, дефицит 3" in report.explanation
    assert "№18 — 5 шт." in report.explanation
