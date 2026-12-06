import asyncio
import json

import httpx
import pytest

from onec_demo.emulator import CATALOG
from onec_demo.intake import preview
from onec_demo.models import DemoError, Intake


def test_preview_keeps_unresolved_items_visible(monkeypatch):
    monkeypatch.setenv("EXTRACTOR", "rules")
    request = Intake(customer_code="DEMO-1", text="2 кабель ВВГ 3х2,5; 1 лампа")
    result = asyncio.run(preview(request, CATALOG))
    assert result.draft is None
    assert [(line.sku, line.qty) for line in result.recognized] == [("CBL-325", 2)]
    assert result.unresolved == ["1 лампа"]


def test_ambiguous_alias_requires_review(monkeypatch):
    monkeypatch.setenv("EXTRACTOR", "rules")
    catalog = CATALOG.model_copy(deep=True)
    for product in catalog.products[:2]:
        product.aliases.append("кабель")
    result = asyncio.run(preview(Intake(customer_code="DEMO-1", text="2 кабель"), catalog))
    assert result.draft is None
    assert result.unresolved == ["2 кабель"]


def test_ollama_output_is_checked_against_catalog(monkeypatch):
    original_client = httpx.AsyncClient
    monkeypatch.setenv("EXTRACTOR", "ollama")

    def respond(request):
        body = json.loads(request.content)
        assert request.url.path == "/api/chat"
        assert body["format"]["type"] == "object"
        prompt = json.loads(body["messages"][1]["content"])
        assert prompt["request"] == "2 переходника"
        assert "DEMO-3" not in body["messages"][1]["content"]
        content = {"items": [{"sku": "NOT-IN-CATALOG", "qty": 2}], "unresolved": []}
        return httpx.Response(200, json={"message": {"content": json.dumps(content)}})

    def fake_client(**kwargs):
        return original_client(transport=httpx.MockTransport(respond), **kwargs)

    monkeypatch.setattr("onec_demo.intake.httpx.AsyncClient", fake_client)
    result = asyncio.run(
        preview(Intake(customer_code="DEMO-3", text="1 LED-9; 2 переходника"), CATALOG)
    )
    assert result.draft is None
    assert [line.model_dump() for line in result.recognized] == [{"sku": "LED-9", "qty": 1}]
    assert result.unresolved == ["Неизвестный артикул NOT-IN-CATALOG"]


def test_quantities_cannot_overflow_on_merge(monkeypatch):
    monkeypatch.setenv("EXTRACTOR", "rules")
    with pytest.raises(DemoError, match="9999"):
        asyncio.run(preview(Intake(customer_code="DEMO-1", text="9000 LED-9; 1000 LED-9"), CATALOG))
