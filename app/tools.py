from dataclasses import dataclass


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    input_schema: dict[str, object]


SHIPPING_QUOTE_TOOL = ToolDefinition(
    name="shipping_quote",
    description="Calculate a shipping price from the documented demo tariff.",
    input_schema={
        "type": "object",
        "properties": {
            "method": {"type": "string", "enum": ["courier", "pickup_point"]},
            "order_total_rub": {"type": "number", "minimum": 0},
        },
        "required": ["method", "order_total_rub"],
    },
)


def shipping_quote(method: str, order_total_rub: float) -> dict[str, object]:
    if method not in {"courier", "pickup_point"}:
        raise ValueError("method must be courier or pickup_point")
    if order_total_rub < 0:
        raise ValueError("order_total_rub must be non-negative")
    if method == "pickup_point":
        price = 350 if order_total_rub < 5000 else 0
    else:
        price = 500 if order_total_rub < 5000 else 250
    return {"method": method, "order_total_rub": order_total_rub, "shipping_price_rub": price}


def execute_tool(name: str, arguments: dict[str, object]) -> dict[str, object]:
    if name != SHIPPING_QUOTE_TOOL.name:
        raise ValueError(f"Unknown tool: {name}")
    method = str(arguments.get("method", ""))
    order_total_rub = float(arguments.get("order_total_rub", -1))
    return shipping_quote(method, order_total_rub)
