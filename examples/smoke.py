"""Run the HTTP and MCP demos against a running gateway and its back end."""

import argparse
import asyncio
import os
import sys
from uuid import uuid4

import httpx
from mcp import Client, StdioServerParameters


def http_demo(gateway: str) -> None:
    with httpx.Client(base_url=gateway.rstrip("/") + "/", timeout=15, trust_env=False) as http:
        request = {"customer_code": "DEMO-1", "text": "2 кабель ВВГ 3х2.5; 4 автомат C16"}
        print("HTTP request:         ", request)
        preview = http.post("preview", json=request)
        preview.raise_for_status()
        assert preview.json()["draft"] is not None
        print("HTTP POST /v1/preview:", preview.status_code, preview.json()["recognized"])
        headers = {"Idempotency-Key": str(uuid4())}
        order = http.post("orders", headers=headers, json=preview.json()["draft"])
        repeat = http.post("orders", headers=headers, json=preview.json()["draft"])
        assert order.status_code == 201 and repeat.status_code == 200
        assert order.json()["order_number"] == repeat.json()["order_number"]
        print("HTTP POST /v1/orders: ", order.status_code, order.json())
        print("HTTP replay:          ", repeat.status_code, repeat.json())
        request["text"] += "; 1 неизвестный кабель"
        unresolved = http.post("preview", json=request)
        unresolved.raise_for_status()
        assert unresolved.json()["draft"] is None
        print("HTTP unresolved:      ", unresolved.json()["unresolved"])


async def mcp_demo() -> None:
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "onec_demo.mcp_server"],
        env={**os.environ, "MCP_ENABLE_DRAFTS": "1"},
    )
    async with Client(server, read_timeout_seconds=15) as client:
        tools = await client.list_tools()
        print("MCP tools:       ", [tool.name for tool in tools.tools])
        stock = await client.call_tool("get_stock", {"sku": "LED-9"})
        assert not stock.is_error
        print(
            "MCP get_stock:   ",
            stock.structured_content["sku"],
            "available =",
            stock.structured_content["available"],
        )
        request = {"customer_code": "DEMO-2", "text": "3 лампа 9 вт"}
        print("MCP request:     ", request)
        result = await client.call_tool("preview_request", {"request": request})
        assert not result.is_error and result.structured_content["draft"] is not None
        print("MCP preview:     ", result.structured_content["recognized"])
        arguments = {"key": str(uuid4()), "draft": result.structured_content["draft"]}
        draft = await client.call_tool("create_draft", arguments)
        assert not draft.is_error and draft.structured_content["status"] == "draft"
        print("MCP create_draft:", draft.structured_content)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway", default="http://127.0.0.1:8000/v1")
    args = parser.parse_args()
    http_demo(args.gateway)
    asyncio.run(mcp_demo())
