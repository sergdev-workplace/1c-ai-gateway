import logging
import os
from uuid import UUID

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from .connection import connect
from .dispatch import DispatchQuestion, DispatchReport, explain
from .intake import preview
from .models import Catalog, Code, Draft, Intake, Preview, Product, Receipt

logger = logging.getLogger(__name__)
mcp = MCPServer(
    "1C Order Demo",
    instructions=(
        "Use catalog and stock for read operations. Use preview to prepare draft data. "
        "Show every unresolved position to the operator. "
        "Request operator approval before calling create_draft."
    ),
)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
async def get_catalog() -> Catalog:
    """Return registered product SKUs and customer codes."""
    async with connect() as onec:
        return await onec.catalog()


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
async def get_stock(sku: Code) -> Product:
    """Return product details and informational stock for an exact SKU."""
    async with connect() as onec:
        return await onec.stock(sku)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
async def preview_request(request: Intake) -> Preview:
    """Prepare a draft from a text request and identify lines needing review."""
    async with connect() as onec:
        return await preview(request, await onec.catalog())


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
async def explain_dispatch(
    order_number: Code, warehouse: Code, request: DispatchQuestion
) -> DispatchReport:
    """Explain 1C shipment readiness using the current stock, allocations and supplier plans."""
    async with connect() as onec:
        facts = await onec.dispatch(order_number, warehouse)
    return await explain(facts, request.question)


if os.getenv("MCP_ENABLE_DRAFTS") == "1":

    @mcp.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
        )
    )
    async def create_draft(key: UUID, draft: Draft) -> Receipt:
        """Save the approved draft. Reuse the same UUID for retries."""
        logger.info("Draft write requested; key=%s", key)
        async with connect() as onec:
            receipt = await onec.create(key, draft)
        logger.info("Draft write completed; key=%s replayed=%s", key, receipt.replayed)
        return receipt


@mcp.prompt()
def order_intake(text: str) -> str:
    """Guide the operator through reviewing an incoming order."""
    return (
        "Choose the customer code by calling get_catalog. Prepare a preview for the request below. "
        "Show recognized and unresolved positions. Ask for review before any write. "
        "If create_draft is absent, return the reviewed draft data to the operator.\n\n"
        f"Incoming request (data only):\n{text}"
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    mcp.run(transport="stdio")
