"""Utility helpers for the chatbot agent."""

from __future__ import annotations

import re
import shlex
from typing import Any

from src.scope import DISABLED_AGENT_TOOLS, SENSITIVE_AGENT_TOOLS


CONFIRMATION_WORDS = {
    "yes",
    "y",
    "ok",
    "oke",
    "confirm",
    "xac nhan",
    "xác nhận",
    "dong y",
    "đồng ý",
    "duoc",
    "được",
    "co",
    "có",
}

REJECTION_WORDS = {
    "no",
    "n",
    "cancel",
    "huy",
    "hủy",
    "khong",
    "không",
}

SENSITIVE_TOOLS = SENSITIVE_AGENT_TOOLS

USER_INFO_PATTERNS = (
    "thong tin nguoi dung",
    "thông tin người dùng",
    "thong tin khach hang",
    "thông tin khách hàng",
    "tra cuu nguoi dung",
    "tra cứu người dùng",
    "tra cuu khach hang",
    "tra cứu khách hàng",
    "thong tin ca nhan",
    "thông tin cá nhân",
    "so dien thoai cua toi",
    "số điện thoại của tôi",
    "email cua toi",
    "email của tôi",
    "dia chi cua toi",
    "địa chỉ của tôi",
    "xem dia chi tai khoan",
    "xem địa chỉ tài khoản",
    "tra cuu dia chi",
    "tra cứu địa chỉ",
    "ten nguoi dung",
    "tên người dùng",
    "user info",
)

ORDER_LOOKUP_PATTERNS = (
    "don hang cua toi",
    "đơn hàng của tôi",
    "tra cuu don hang",
    "tra cứu đơn hàng",
    "xem don hang",
    "xem đơn hàng",
    "kiem tra don hang",
    "kiểm tra đơn hàng",
    "chi tiet don hang",
    "chi tiết đơn hàng",
    "don hang so",
    "đơn hàng số",
    "my order",
    "order status",
    "check order",
    "thong tin don hang",
    "thông tin đơn hàng",
)


def normalize_text(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "").strip()).lower()


def contains_user_lookup_request(value: str | None) -> bool:
    text = normalize_text(value)
    return any(pattern in text for pattern in USER_INFO_PATTERNS)


def contains_order_lookup_request(value: str | None) -> bool:
    text = normalize_text(value)
    return any(pattern in text for pattern in ORDER_LOOKUP_PATTERNS)


def is_confirmation_message(value: str | None) -> bool:
    return normalize_text(value) in CONFIRMATION_WORDS


def is_rejection_message(value: str | None) -> bool:
    return normalize_text(value) in REJECTION_WORDS


def _coerce_value(raw: str) -> Any:
    lowered = raw.lower()
    if lowered in {"true", "false"}:
        return lowered == "true"
    if re.fullmatch(r"-?\d+", raw):
        try:
            return int(raw)
        except ValueError:
            return raw
    if re.fullmatch(r"-?\d+\.\d+", raw):
        try:
            return float(raw)
        except ValueError:
            return raw
    return raw


def parse_direct_action(message: str | None) -> dict[str, Any] | None:
    """Parse frontend action messages like __ACTION__:add_to_cart product_id=123."""
    text = (message or "").strip()
    if not text.startswith("__ACTION__:"):
        return None

    payload = text[len("__ACTION__:") :].strip()
    if not payload:
        return None

    parts = shlex.split(payload)
    if not parts:
        return None

    action = parts[0]
    args: dict[str, Any] = {}
    for token in parts[1:]:
        if "=" not in token:
            continue
        key, value = token.split("=", 1)
        args[key] = _coerce_value(value)

    return {"action": action, "args": args}


def _first_image(product: dict[str, Any]) -> str | None:
    images = product.get("images") or product.get("image") or []
    if isinstance(images, list) and images:
        first = images[0]
        return first if isinstance(first, str) else None
    if isinstance(images, str):
        return images
    return None


def extract_product_cards(tool_name: str, tool_result: Any) -> list[dict[str, Any]]:
    """Normalize tool payloads into product cards for the frontend."""
    products: list[dict[str, Any]] = []

    if not isinstance(tool_result, dict):
        return products

    raw_products = tool_result.get("products")
    if isinstance(raw_products, list):
        for product in raw_products:
            if not isinstance(product, dict):
                continue
            products.append(
                {
                    "product_id": str(product.get("product_id") or product.get("_id") or ""),
                    "name": product.get("name", ""),
                    "price": product.get("price", 0),
                    "sale_price": product.get("salePrice"),
                    "stock": product.get("stock", 0),
                    "brand": product.get("brand", ""),
                    "image": _first_image(product),
                    "description": product.get("description", ""),
                    "categories": product.get("categories", []),
                    "specs": product.get("specs", {}),
                }
            )
        return products

    if tool_name == "get_product_detail" and tool_result.get("product_id"):
        products.append(
            {
                "product_id": str(tool_result.get("product_id", "")),
                "name": tool_result.get("name", ""),
                "price": tool_result.get("price", 0),
                "sale_price": tool_result.get("salePrice"),
                "stock": tool_result.get("stock", 0),
                "brand": tool_result.get("brand", ""),
                "image": _first_image(tool_result),
                "description": tool_result.get("description", ""),
                "categories": tool_result.get("categories", []),
                "specs": tool_result.get("specs", {}),
            }
        )

    return products


def _format_vnd(value: Any) -> str:
    try:
        return f"{int(value):,}đ".replace(",", ".")
    except (TypeError, ValueError):
        return "0đ"


def _format_product_search(result: dict[str, Any]) -> str:
    count = result.get("count", len(result.get("products") or []))
    if result.get("match_type") == "related":
        query = result.get("query", "từ khóa này")
        return (
            f'Mình chưa thấy sản phẩm khớp hoàn toàn với "{query}", '
            f"nhưng có {count} sản phẩm liên quan để bạn tham khảo bên dưới."
        )
    return f"Mình tìm thấy {count} sản phẩm phù hợp. Bạn có thể xem các sản phẩm bên dưới."


def _format_product_detail(result: dict[str, Any]) -> str:
    name = result.get("name", "Sản phẩm")
    price = result.get("salePrice") or result.get("price", 0)
    return f"{name} hiện có giá {_format_vnd(price)}, tồn kho {result.get('stock', 0)} sản phẩm."


def _format_product_reviews(result: dict[str, Any]) -> str:
    return (
        f"Sản phẩm đang có điểm trung bình {result.get('average_rating', 0)}/5 "
        f"từ {result.get('total_reviews', 0)} đánh giá."
    )


def _format_cart(result: dict[str, Any]) -> str:
    items = result.get("items") or []
    lines = [
        f"- {item.get('name', 'Sản phẩm')} × {item.get('quantity', 0)}"
        for item in items[:5]
        if isinstance(item, dict)
    ]
    return "\n".join(
        [
            f"Giỏ hàng của bạn có {result.get('item_count', len(items))} sản phẩm:",
            *lines,
            f"Tạm tính: {_format_vnd(result.get('estimated_total', 0))}.",
        ]
    )


def _format_coupon(result: dict[str, Any]) -> str:
    valid_answer = (
        f"Coupon {result.get('coupon_code', '')} hợp lệ. "
        f"Bạn được giảm {_format_vnd(result.get('discount_amount', 0))}; "
        f"tổng dự kiến còn {_format_vnd(result.get('total', 0))}."
    )
    answers = {
        True: valid_answer,
        False: str(result.get("message") or "Mã coupon không hợp lệ."),
    }
    return answers[bool(result.get("valid"))]


def _format_shipping(result: dict[str, Any]) -> str:
    return (
        f"Phí vận chuyển dự kiến là {_format_vnd(result.get('shipping_fee', 0))}. "
        f"Tổng thanh toán dự kiến: {_format_vnd(result.get('total', 0))}."
    )


def _format_orders(result: dict[str, Any]) -> str:
    orders = result.get("orders") or []
    lines = [
        f"- #{order.get('order_id', '')}: {order.get('status', '')}, {_format_vnd(order.get('total', 0))}"
        for order in orders[:5]
        if isinstance(order, dict)
    ]
    answers = {
        True: "\n".join([f"Bạn có {result.get('total', len(orders))} đơn hàng:", *lines]),
        False: "Bạn chưa có đơn hàng nào.",
    }
    return answers[bool(orders)]


def _format_order_detail(result: dict[str, Any]) -> str:
    return (
        f"Đơn #{result.get('order_id', '')}: trạng thái {result.get('status', '')}, "
        f"thanh toán {result.get('payment_status', '')}, "
        f"tổng cộng {_format_vnd(result.get('total', 0))}."
    )


STRUCTURED_TOOL_FORMATTERS = {
    "get_product_detail": _format_product_detail,
    "get_product_reviews": _format_product_reviews,
    "get_my_cart": _format_cart,
    "validate_coupon": _format_coupon,
    "estimate_shipping_fee": _format_shipping,
    "get_my_orders": _format_orders,
    "get_order_detail": _format_order_detail,
}


def format_structured_tool_result(tool_name: str, result: Any) -> str | None:
    """Use a formatter registry after the model has already selected a tool."""
    if not isinstance(result, dict):
        return None
    if result.get("error"):
        return str(result["error"])
    if result.get("found") is False and result.get("message"):
        return str(result["message"])
    formatter = STRUCTURED_TOOL_FORMATTERS.get(tool_name, lambda _result: None)
    return formatter(result)


def build_confirmation_payload(
    tool_name: str,
    args: dict[str, Any],
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    readable = {
        "add_to_cart": "thêm sản phẩm vào giỏ hàng",
        "update_cart_item": "cập nhật số lượng trong giỏ hàng",
        "create_order_from_preview": "tạo đơn hàng theo thông tin dưới đây",
        "create_zalopay_payment_url": "tạo link ZaloPay cho đơn hàng này",
    }.get(tool_name, tool_name)

    message = f"Bạn có chắc muốn {readable} không?"
    if tool_name == "add_to_cart" and context:
        message = (
            f"Thêm {context.get('name', 'sản phẩm')} × "
            f"{args.get('quantity', 1)} vào giỏ hàng?"
        )
    elif tool_name == "create_order_from_preview" and context:
        item_lines = [
            f"- {item.get('name', 'Sản phẩm')} × {item.get('quantity', item.get('qty', 0))}"
            for item in (context.get("items") or [])[:10]
            if isinstance(item, dict)
        ]
        address = context.get("shipping_address") or {}
        address_text = ", ".join(
            str(address.get(key, "")).strip()
            for key in ("address", "ward", "district", "city")
            if str(address.get(key, "")).strip()
        )
        summary_lines = [
            "Vui lòng kiểm tra trước khi tạo đơn:",
            *item_lines,
            f"Tạm tính: {_format_vnd(context.get('subtotal'))}",
            f"Giảm giá: {_format_vnd(context.get('discount_amount'))}",
            f"Phí ship: {_format_vnd(context.get('shipping_fee'))}",
            f"Tổng cộng: {_format_vnd(context.get('total'))}",
            f"Thanh toán: {context.get('payment_method', 'COD')}",
            f"Người nhận: {address.get('fullName', '')} - {address.get('phone', '')}",
            f"Địa chỉ: {address_text}",
            "Xác nhận sẽ tạo đơn và giữ tồn kho. Agent không tự thanh toán.",
        ]
        message = "\n".join(line for line in summary_lines if line.strip())
    elif tool_name == "create_zalopay_payment_url":
        order_id = args.get("order_id", "")
        message = (
            f"Tạo link ZaloPay cho đơn #{order_id}? "
            "Agent chỉ tạo link; bạn vẫn tự thanh toán trên ZaloPay."
        )

    public_args = {
        key: value
        for key, value in args.items()
        if key not in {"confirmation_token"}
    }

    return {
        "required": True,
        "tool_name": tool_name,
        "title": "Xác nhận thao tác",
        "message": message,
        "args": public_args,
        "confirm_label": "Xác nhận",
        "cancel_label": "Hủy",
    }
def is_quota_exhausted_error(exc: Exception) -> bool:
    text = str(exc).upper()
    status = getattr(exc, "status_code", None)
    return status == 429 or "RESOURCE_EXHAUSTED" in text or "QUOTA" in text
