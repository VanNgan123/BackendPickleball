"""Shipping fee calculation against the authenticated user's live cart."""

from __future__ import annotations

import httpx

from src.config import BACKEND_URL


def _auth_headers(user_token: str | None) -> dict[str, str]:
    if not user_token:
        return {}
    token = user_token.replace("Bearer ", "").strip()
    return {"Authorization": f"Bearer {token}"}


async def execute_estimate_shipping_fee(
    user_token: str | None = None,
    **_kwargs,
) -> dict:
    if not user_token:
        return {"error": "Bạn cần đăng nhập để tính phí ship."}

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{BACKEND_URL}/api/orders/agent/quote",
                json={},
                headers=_auth_headers(user_token),
            )
            if resp.status_code == 401:
                return {"error": "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại."}
            if resp.status_code == 400:
                return {"error": resp.json().get("message", "Không thể tính phí ship.")}
            resp.raise_for_status()
            data = resp.json().get("data", {})
            return {
                "subtotal": data.get("subtotal", 0),
                "shipping_fee": data.get("shipping_fee", 0),
                "free_shipping_threshold": data.get("free_shipping_threshold", 0),
                "total": data.get("total", 0),
            }
    except httpx.HTTPStatusError as e:
        return {"error": f"Lỗi API ({e.response.status_code}): {e.response.text[:200]}"}
    except Exception as e:
        return {"error": f"Không thể tính phí ship: {str(e)}"}


SHIPPING_TOOL_DECLARATION = {
    "name": "estimate_shipping_fee",
    "description": "Tính phí vận chuyển từ giỏ hàng thật của tài khoản đang đăng nhập.",
    "parameters": {
        "type": "object",
        "properties": {},
        "required": [],
    },
}
