import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

import httpx
from pydantic import TypeAdapter, ValidationError

from .dispatch import DispatchFacts
from .models import Catalog, DemoError, Draft, Product, Receipt


class OneC:
    def __init__(self, http: httpx.AsyncClient):
        self.http = http

    async def request(self, method: str, path: str, **kwargs) -> httpx.Response:
        try:
            response = await self.http.request(method, path, **kwargs)
        except httpx.TimeoutException as exc:
            raise DemoError(504, "onec_timeout", "Истекло время ожидания ответа 1С.") from exc
        except httpx.RequestError as exc:
            raise DemoError(502, "onec_unavailable", "Сервис 1С недоступен.") from exc
        if response.status_code in {404, 409, 422}:
            try:
                error = response.json()["error"]
                code, message = error["code"], error["message"]
            except (TypeError, KeyError, ValueError):
                pass
            else:
                if isinstance(code, str) and isinstance(message, str):
                    raise DemoError(response.status_code, code, message)
        if not response.is_success:
            raise DemoError(502, "onec_error", f"Сервис 1С ответил HTTP {response.status_code}.")
        return response

    async def catalog(self) -> Catalog:
        response = await self.request("GET", "catalog")
        return decode(response, TypeAdapter(Catalog))

    async def stock(self, sku: str) -> Product:
        response = await self.request("GET", f"stock/{sku}")
        return decode(response, TypeAdapter(Product))

    async def dispatch(self, order_number: str, warehouse: str) -> DispatchFacts:
        response = await self.request("GET", f"dispatch/{order_number}/{warehouse}")
        return decode(response, TypeAdapter(DispatchFacts))

    async def create(self, key: UUID, draft: Draft) -> Receipt:
        payload = draft.model_dump(mode="json")
        payload["items"].sort(key=lambda line: line["sku"])
        response = await self.request(
            "POST", "orders", json=payload, headers={"Idempotency-Key": str(key)}
        )
        return decode(response, TypeAdapter(Receipt))


def decode[T](response: httpx.Response, schema: TypeAdapter[T]) -> T:
    try:
        return schema.validate_json(response.content)
    except ValidationError as exc:
        raise DemoError(502, "onec_contract", "Ответ 1С не соответствует контракту.") from exc


@asynccontextmanager
async def connect() -> AsyncIterator[OneC]:
    url = os.getenv("ONEC_BASE_URL", "http://127.0.0.1:8001/v1")
    user = os.getenv("ONEC_USER")
    auth = (user, os.getenv("ONEC_PASSWORD", "")) if user else None
    async with httpx.AsyncClient(
        base_url=url.rstrip("/") + "/", auth=auth, timeout=10.0, trust_env=False
    ) as http:
        yield OneC(http)
