"""Provider-neutral tool registry for Agent function calling."""

from src.scope import AUTHENTICATED_AGENT_TOOLS, ENABLED_AGENT_TOOLS
from src.tools.cart_tools import (
    CART_TOOL_DECLARATIONS,
    execute_add_to_cart,
    execute_get_my_cart,
    execute_update_cart_item,
)
from src.tools.coupon_tools import COUPON_TOOL_DECLARATION, execute_validate_coupon
from src.tools.order_tools import (
    ORDER_TOOL_DECLARATIONS,
    execute_create_order_from_preview,
    execute_get_my_orders,
    execute_get_order_detail,
    execute_preview_order_from_cart,
)
from src.tools.payment_tools import (
    PAYMENT_TOOL_DECLARATION,
    execute_create_zalopay_payment_url,
)
from src.tools.product_tools import (
    PRODUCT_TOOL_DECLARATIONS,
    execute_get_product_detail,
    execute_get_product_reviews,
    execute_search_products,
)
from src.tools.rag_tool import KNOWLEDGE_TOOL_DECLARATION, execute_search_knowledge_base
from src.tools.shipping_tools import SHIPPING_TOOL_DECLARATION, execute_estimate_shipping_fee

ALL_TOOL_DECLARATIONS = [
    KNOWLEDGE_TOOL_DECLARATION,
    *PRODUCT_TOOL_DECLARATIONS,
    *CART_TOOL_DECLARATIONS,
    COUPON_TOOL_DECLARATION,
    SHIPPING_TOOL_DECLARATION,
    *ORDER_TOOL_DECLARATIONS,
    PAYMENT_TOOL_DECLARATION,
]

TOOL_EXECUTOR_MAP = {
    "search_knowledge_base": execute_search_knowledge_base,
    "search_products": execute_search_products,
    "get_product_detail": execute_get_product_detail,
    "get_product_reviews": execute_get_product_reviews,
    "get_my_cart": execute_get_my_cart,
    "add_to_cart": execute_add_to_cart,
    "update_cart_item": execute_update_cart_item,
    "validate_coupon": execute_validate_coupon,
    "estimate_shipping_fee": execute_estimate_shipping_fee,
    "get_my_orders": execute_get_my_orders,
    "get_order_detail": execute_get_order_detail,
    "preview_order_from_cart": execute_preview_order_from_cart,
    "create_order_from_preview": execute_create_order_from_preview,
    "create_zalopay_payment_url": execute_create_zalopay_payment_url,
}

PUBLIC_TOOL_DECLARATIONS = [
    declaration
    for declaration in ALL_TOOL_DECLARATIONS
    if declaration["name"] not in AUTHENTICATED_AGENT_TOOLS
]


def tool_declarations_for(user_token: str | None) -> list[dict]:
    """Danh sách tool khai báo cho model theo trạng thái đăng nhập."""
    return ALL_TOOL_DECLARATIONS if user_token else PUBLIC_TOOL_DECLARATIONS


_registered_names = tuple(declaration["name"] for declaration in ALL_TOOL_DECLARATIONS)
if _registered_names != ENABLED_AGENT_TOOLS:
    raise RuntimeError(
        "Tool registry is out of sync with src.scope.ENABLED_AGENT_TOOLS: "
        f"registered={_registered_names!r} expected={ENABLED_AGENT_TOOLS!r}"
    )

__all__ = [
    "ALL_TOOL_DECLARATIONS",
    "PUBLIC_TOOL_DECLARATIONS",
    "TOOL_EXECUTOR_MAP",
    "tool_declarations_for",
]
