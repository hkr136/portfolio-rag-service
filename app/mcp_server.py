"""stdio MCP server exposing the same deterministic shipping tool as the HTTP service."""

from mcp.server.fastmcp import FastMCP

from app.tools import shipping_quote

mcp = FastMCP("portfolio-rag-tools")


@mcp.tool()
def get_shipping_quote(method: str, order_total_rub: float) -> dict[str, object]:
    """Return the documented demo shipping price in RUB."""
    return shipping_quote(method, order_total_rub)


if __name__ == "__main__":
    mcp.run(transport="stdio")
