import asyncio
import os
import socket
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Thread
from uuid import uuid4

import pytest
import uvicorn
from fastapi.testclient import TestClient
from mcp import Client, StdioServerParameters

from onec_demo.emulator import app as emulator
from onec_demo.gateway import app as gateway


@pytest.fixture
def endpoint(monkeypatch, tmp_path):
    db = tmp_path / "demo.sqlite3"
    monkeypatch.setenv("DEMO_DB", str(db))
    monkeypatch.setenv("EXTRACTOR", "rules")
    monkeypatch.delenv("ONEC_USER", raising=False)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}/v1"
    monkeypatch.setenv("ONEC_BASE_URL", url)
    server = uvicorn.Server(uvicorn.Config(emulator, log_level="error", ws="none"))
    thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        until = time.monotonic() + 10
        while not server.started and time.monotonic() < until:
            time.sleep(0.01)
        assert server.started
        yield url, db
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        sock.close()


def test_gateway_preview_and_explicit_write(endpoint):
    _, db = endpoint
    with TestClient(gateway) as api:
        preview = api.post(
            "/v1/preview", json={"customer_code": "DEMO-1", "text": "2 LED-9; 1 розетка"}
        )
        assert preview.status_code == 200 and preview.json()["draft"] is None
        complete = api.post(
            "/v1/preview", json={"customer_code": "DEMO-1", "text": "2 LED-9; 1 SCK-W"}
        )
        draft = complete.json()["draft"]
        assert not db.exists()
        headers = {"Idempotency-Key": str(uuid4())}
        created = api.post("/v1/orders", headers=headers, json=draft)
        assert created.status_code == 201
        assert created.json()["status"] == "draft"
        assert created.json()["replayed"] is False
        draft["items"].reverse()
        replay = api.post("/v1/orders", headers=headers, json=draft)
        assert replay.status_code == 200
        assert replay.json()["order_number"] == created.json()["order_number"]
        assert replay.json()["replayed"] is True
        draft["items"][0]["qty"] += 1
        conflict = api.post("/v1/orders", headers=headers, json=draft)
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "idempotency_conflict"


@pytest.mark.parametrize(
    ("code", "sku", "qty", "expected"),
    [
        ("DEMO-1", "BAD-SKU", 1, "unknown_sku"),
        ("DEMO-99", "LED-9", 1, "unknown_customer"),
        ("DEMO-1", "LED-9", 0, "invalid_request"),
        ("DEMO-1", "LED-9", "2", "invalid_request"),
    ],
)
def test_invalid_orders_are_rejected(endpoint, code, sku, qty, expected):
    with TestClient(gateway) as api:
        response = api.post(
            "/v1/orders",
            headers={"Idempotency-Key": str(uuid4())},
            json={"customer_code": code, "items": [{"sku": sku, "qty": qty}]},
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == expected


def test_concurrent_retries_return_one_order(endpoint):
    _, db = endpoint
    headers = {"Idempotency-Key": str(uuid4())}
    draft = {"customer_code": "DEMO-1", "items": [{"sku": "LED-9", "qty": 2}]}
    with TestClient(gateway) as api, ThreadPoolExecutor(max_workers=4) as workers:
        calls = [
            workers.submit(api.post, "/v1/orders", headers=headers, json=draft) for _ in range(4)
        ]
        responses = [call.result() for call in calls]
    assert sorted(response.status_code for response in responses) == [200, 200, 200, 201]
    assert len({response.json()["order_number"] for response in responses}) == 1
    with sqlite3.connect(db) as connection:
        assert connection.execute("SELECT COUNT(*) FROM orders").fetchone() == (1,)


@pytest.mark.parametrize("writes", ["0", "1"])
def test_mcp_over_stdio(endpoint, writes):
    url, _ = endpoint
    env = {**os.environ, "ONEC_BASE_URL": url, "MCP_ENABLE_DRAFTS": writes}
    server = StdioServerParameters(
        command=sys.executable, args=["-m", "onec_demo.mcp_server"], env=env
    )

    async def verify():
        async with Client(server, read_timeout_seconds=15) as client:
            tools = {tool.name for tool in (await client.list_tools()).tools}
            assert ("create_draft" in tools) == (writes == "1")
            stock = await client.call_tool("get_stock", {"sku": "LED-9"})
            assert not stock.is_error and stock.structured_content["available"] == 220
            proposal = await client.call_tool(
                "preview_request", {"request": {"customer_code": "DEMO-2", "text": "1 LED-9"}}
            )
            assert not proposal.is_error
            assert proposal.structured_content["recognized"] == [{"sku": "LED-9", "qty": 1}]
            if writes == "1":
                arguments = {"key": str(uuid4()), "draft": proposal.structured_content["draft"]}
                first = await client.call_tool("create_draft", arguments)
                repeat = await client.call_tool("create_draft", arguments)
                assert not first.is_error and not repeat.is_error
                assert repeat.structured_content["replayed"] is True
                assert (
                    first.structured_content["order_number"]
                    == repeat.structured_content["order_number"]
                )

    asyncio.run(verify())
