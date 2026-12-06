from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, Header, Response

from .connection import connect
from .dispatch import DispatchFacts, DispatchQuestion, DispatchReport, explain
from .http_errors import install_error_handlers
from .intake import preview
from .models import Catalog, Code, Draft, ErrorEnvelope, Intake, Preview, Product, Receipt

app = FastAPI(
    title="Шлюз заявок для 1С",
    responses={code: {"model": ErrorEnvelope} for code in (422, 502, 504)},
)
install_error_handlers(app)


@app.get("/v1/catalog")
async def catalog() -> Catalog:
    async with connect() as onec:
        return await onec.catalog()


@app.get("/v1/stock/{sku}", responses={404: {"model": ErrorEnvelope}})
async def stock(sku: Code) -> Product:
    async with connect() as onec:
        return await onec.stock(sku)


@app.post("/v1/preview")
async def preview_request(request: Intake) -> Preview:
    async with connect() as onec:
        return await preview(request, await onec.catalog())


@app.get("/v1/dispatch/{order_number}/{warehouse}", responses={404: {"model": ErrorEnvelope}})
async def dispatch_facts(order_number: Code, warehouse: Code) -> DispatchFacts:
    async with connect() as onec:
        return await onec.dispatch(order_number, warehouse)


@app.post(
    "/v1/dispatch/{order_number}/{warehouse}/explain", responses={404: {"model": ErrorEnvelope}}
)
async def explain_dispatch(
    order_number: Code, warehouse: Code, request: DispatchQuestion
) -> DispatchReport:
    facts = await dispatch_facts(order_number, warehouse)
    return await explain(facts, request.question)


@app.post(
    "/v1/orders",
    status_code=201,
    responses={200: {"model": Receipt}, 409: {"model": ErrorEnvelope}},
)
async def create_order(
    response: Response,
    draft: Draft,
    key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> Receipt:
    async with connect() as onec:
        receipt = await onec.create(key, draft)
    if receipt.replayed:
        response.status_code = 200
    return receipt
