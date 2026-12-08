"""Read-only order tools for the chatbot agent."""

from __future__ import annotations

import httpx

from src.config import BACKEND_URL

_AUTH_REQUIRED_MSG = {
    "error": "Ban can dang nhap de xem thong tin don hang."
}


def _auth_headers(user_token: str | None) -> dict[str, str]:
    if not user_token:
        return {}
    token = user_token.replace("Bearer ", "").strip()
    return {"Authorization": f"Bearer {token}"}


async def execute_get_my_orders(user_token: str | None = None, **_kwargs) -> dict:
    if not user_token:
        return _AUTH_REQUIRED_MSG

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{BACKEND_URL}/api/orders/my-orders",
                headers=_auth_headers(user_token),
            )
            if resp.status_code == 401:
                return {
                    "error": "Phien dang nhap da het han. Vui long dang nhap lai."
                }
            resp.raise_for_status()
            orders_raw = resp.json().get("data", [])
            orders = orders_raw if isinstance(orders_raw, list) else []

            simplified = []
            for order in orders[:10]:
                simplified.append(
                    {
                        "order_id": str(order.get("_id", "")),
                        "status": order.get("status", ""),
                        "payment_status": order.get("paymentStatus", ""),
                        "payment_method": order.get("paymentMethod", ""),
                        "total": order.get("total", 0),
                        "created_at": order.get("createdAt", ""),
                        "item_count": len(order.get("items", [])),
                    }
                )

            return {
                "found": bool(simplified),
                "total": len(orders),
                "orders": simplified,
            }
    except httpx.HTTPStatusError as e:
        return {"error": f"Loi API ({e.response.status_code}): {e.response.text[:200]}"}
    except Exception as e:
        return {"error": f"Khong the lay danh sach don hang: {str(e)}"}


async def execute_get_order_detail(
    order_id: str,
    user_token: str | None = None,
    **_kwargs,
) -> dict:
    if not user_token:
        return _AUTH_REQUIRED_MSG
    if not order_id:
        return {"error": "order_id la bat buoc."}

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{BACKEND_URL}/api/orders/{order_id}",
                headers=_auth_headers(user_token),
            )
            if resp.status_code == 401:
                return {
                    "error": "Phien dang nhap da het han. Vui long dang nhap lai."
                }
            if resp.status_code == 403:
                return {"error": "Ban khong co quyen xem don hang nay."}
            if resp.status_code == 404:
                return {"error": "Khong tim thay don hang voi ma nay."}
            resp.raise_for_status()
            order = resp.json().get("data", {})

            items = []
            for item in order.get("items", []):
                product = item.get("productId")
                product_name = (
                    product.get("name", "San pham")
                    if isinstance(product, dict)
                    else f"San pham ID: {item.get('productId', '')}"
                )
                items.append(
                    {
                        "name": product_name,
                        "qty": item.get("qty", 0),
                        "price": item.get("price", 0),
                    }
                )

            return {
                "order_id": str(order.get("_id", "")),
                "status": order.get("status", ""),
                "payment_status": order.get("paymentStatus", ""),
                "payment_method": order.get("paymentMethod", ""),
                "subtotal": order.get("subtotal", 0),
                "shipping_fee": order.get("shippingFee", 0),
                "discount_amount": order.get("discountAmount", 0),
                "total": order.get("total", 0),
                "coupon_code": order.get("couponCode"),
                "shipping_address": order.get("shippingAddress", {}),
                "items": items,
                "created_at": order.get("createdAt", ""),
                "paid_at": order.get("paidAt"),
            }
    except httpx.HTTPStatusError as e:
        return {"error": f"Loi API ({e.response.status_code}): {e.response.text[:200]}"}
    except Exception as e:
        return {"error": f"Khong the lay thong tin don hang: {str(e)}"}


async def execute_preview_order_from_cart(
    shipping_address: dict,
    payment_method: str = "COD",
    coupon_code: str | None = None,
    user_token: str | None = None,
    items: list | None = None,
    **_kwargs,
) -> dict:
    """Create a short-lived preview only; this does not create an order.

    `items` ([{product_id, size}]) = "Mua ngay": chi dat cac san pham da chon trong
    cuoc chat; bo trong thi dat ca gio hang nhu truoc.
    """
    if not user_token:
        return {"error": "Bạn cần đăng nhập để xem trước đơn hàng."}
    if not isinstance(shipping_address, dict):
        return {"error": "shipping_address là bắt buộc."}

    payload = {
        "shippingAddress": shipping_address,
        "paymentMethod": payment_method,
    }
    if coupon_code:
        payload["couponCode"] = coupon_code
    selection = [
        {"productId": str(item.get("product_id")), "size": str(item.get("size") or "").strip()}
        for item in (items or [])
        if isinstance(item, dict) and item.get("product_id")
    ]
    if selection:
        payload["items"] = selection

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{BACKEND_URL}/api/orders/agent/preview",
                json=payload,
                headers=_auth_headers(user_token),
            )
            if resp.status_code == 401:
                return {"error": "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại."}
            if resp.status_code == 400:
                return {"error": resp.json().get("message", "Không thể xem trước đơn hàng.")}
            resp.raise_for_status()
            return resp.json().get("data", {})
    except httpx.HTTPStatusError as e:
        return {"error": f"Lỗi API ({e.response.status_code}): {e.response.text[:200]}"}
    except Exception as e:
        return {"error": f"Không thể xem trước đơn hàng: {str(e)}"}


async def execute_create_order_from_preview(
    confirmation_token: str,
    user_token: str | None = None,
    **_kwargs,
) -> dict:
    """Consume a backend preview token after explicit user confirmation."""
    if not user_token:
        return {"error": "Bạn cần đăng nhập để tạo đơn hàng."}
    if not confirmation_token:
        return {"error": "confirmation_token là bắt buộc."}

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                f"{BACKEND_URL}/api/orders/agent/confirm",
                json={"confirmationToken": confirmation_token},
                headers=_auth_headers(user_token),
            )
            if resp.status_code == 401:
                return {"error": "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại."}
            if resp.status_code == 400:
                return {"error": resp.json().get("message", "Không thể tạo đơn hàng.")}
            resp.raise_for_status()
            payload = resp.json()
            order = payload.get("data", {})
            return {
                "order_id": str(order.get("_id", "")),
                "status": order.get("status", ""),
                "payment_status": order.get("paymentStatus", ""),
                "payment_method": order.get("paymentMethod", ""),
                "subtotal": order.get("subtotal", 0),
                "shipping_fee": order.get("shippingFee", 0),
                "discount_amount": order.get("discountAmount", 0),
                "total": order.get("total", 0),
                "replayed": bool(payload.get("replayed")),
                "message": payload.get("message", "Đặt hàng thành công."),
            }
    except httpx.HTTPStatusError as e:
        return {"error": f"Lỗi API ({e.response.status_code}): {e.response.text[:200]}"}
    except Exception as e:
        return {"error": f"Không thể tạo đơn hàng: {str(e)}"}


ORDER_TOOL_DECLARATIONS = [
    {
        "name": "get_my_orders",
        "description": "Lay danh sach don hang cua nguoi dung dang dang nhap.",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "get_order_detail",
        "description": "Lay chi tiet mot don hang theo order_id.",
        "parameters": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string"},
            },
            "required": ["order_id"],
        },
    },
    {
        "name": "preview_order_from_cart",
        "description": (
            "Tạo bản xem trước ngắn hạn từ giỏ hàng thật. Chưa tạo đơn và chưa trừ kho. "
            "Phải cho người dùng xem tóm tắt rồi xin xác nhận."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "shipping_address": {
                    "type": "object",
                    "properties": {
                        "fullName": {"type": "string"},
                        "phone": {"type": "string"},
                        "address": {"type": "string"},
                        "city": {"type": "string"},
                        "district": {"type": "string"},
                        "ward": {"type": "string"},
                    },
                    "required": ["fullName", "phone", "address"],
                },
                "payment_method": {
                    "type": "string",
                    "enum": ["COD", "ZaloPay"],
                },
                "coupon_code": {"type": "string"},
            },
            "required": ["shipping_address", "payment_method"],
        },
    },
    {
        "name": "create_order_from_preview",
        "description": (
            "Tạo đúng một đơn từ confirmation_token của bản xem trước. "
            "Chỉ được gọi sau khi người dùng xác nhận rõ ràng."
        ),
        "parameters": {
            "type": "object",
            "properties": {"confirmation_token": {"type": "string"}},
            "required": ["confirmation_token"],
        },
    },
]
