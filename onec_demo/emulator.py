import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, Header, Response

from .http_errors import install_error_handlers
from .models import Catalog, Code, DemoError, Draft, ErrorEnvelope, Product, Receipt

app = FastAPI(title="Демо HTTP API 1С", version="1.0.0")
install_error_handlers(app)
CATALOG = Catalog.model_validate_json(
    (Path(__file__).parent / "data" / "catalog.json").read_bytes()
)
PRODUCTS = {p.sku: p for p in CATALOG.products}
CUSTOMERS = {c.code for c in CATALOG.customers}


@app.get("/v1/catalog")
def catalog() -> Catalog:
    return CATALOG


@app.get("/v1/dispatch/{order_number}/{warehouse}", include_in_schema=False)
def dispatch_requires_onec(order_number: Code, warehouse: Code) -> None:
    raise DemoError(422, "dispatch_requires_onec", "Для диспетчера подключите учебную базу 1С.")


@app.get(
    "/v1/stock/{sku}",
    responses={code: {"model": ErrorEnvelope} for code in (404, 409, 422)},
)
def stock(sku: Code) -> Product:
    if sku not in PRODUCTS:
        raise DemoError(404, "unknown_sku", "Артикул отсутствует в справочнике.")
    return PRODUCTS[sku]


@app.post(
    "/v1/orders",
    status_code=201,
    responses={
        200: {"model": Receipt, "description": "Повторная отправка того же черновика"},
        **{code: {"model": ErrorEnvelope} for code in (409, 422, 500)},
    },
)
def orders(
    response: Response,
    draft: Draft,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> Receipt:
    payload = draft.model_dump(mode="json")
    payload["items"].sort(key=lambda line: line["sku"])
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    db_path = os.getenv("DEMO_DB", "demo-orders.sqlite3")
    with closing(sqlite3.connect(db_path, timeout=5.0)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS orders ("
            "number INTEGER PRIMARY KEY, key TEXT UNIQUE NOT NULL, payload TEXT NOT NULL)"
        )
        db.execute("BEGIN IMMEDIATE")
        stored = db.execute("SELECT number, payload FROM orders WHERE key = ?", (str(key),))
        existing = stored.fetchone()
        if existing:
            number, original = existing
            if original != canonical:
                raise DemoError(409, "idempotency_conflict", "Этот ключ занят другой заявкой.")
            response.status_code = 200
            return Receipt(order_number=f"DEMO-{number:06}", status="draft", replayed=True)

        validate_references(draft)
        result = db.execute(
            "INSERT INTO orders (key, payload) VALUES (?, ?)", (str(key), canonical)
        )
        return Receipt(order_number=f"DEMO-{result.lastrowid:06}", status="draft", replayed=False)


def validate_references(draft: Draft) -> None:
    if draft.customer_code not in CUSTOMERS:
        raise DemoError(422, "unknown_customer", "Код клиента отсутствует в справочнике.")
    if any(line.sku not in PRODUCTS for line in draft.items):
        raise DemoError(422, "unknown_sku", "В заказе есть неизвестный артикул.")
