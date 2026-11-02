"""Coupon validation against the authenticated user's live cart."""

from __future__ import annotations

import httpx

from src.config import BACKEND_URL


def _auth_headers(user_token: str | None) -> dict[str, str]:
    if not user_token:
        return {}
    token = user_token.replace("Bearer ", "").strip()
    return {"Authorization": f"Bearer {token}"}


async def execute_validate_coupon(
    code: str,
    user_token: str | None = None,
    **_kwargs,
) -> dict:
    if not user_token:
        return {"error": "Bạn cần đăng nhập để kiểm tra coupon."}
    if not code:
        return {"error": "code là bắt buộc."}

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{BACKEND_URL}/api/orders/agent/quote",
                json={"couponCode": code},
                headers=_auth_headers(user_token),
            )
            if resp.status_code == 401:
                return {"error": "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại."}
            if resp.status_code == 400:
                return {
                    "valid": False,
                    "message": resp.json().get("message", "Mã coupon không hợp lệ"),
                }
            resp.raise_for_status()
            data = resp.json().get("data", {})
            return {
                "valid": True,
                "coupon_code": (data.get("coupon") or {}).get("code", code),
                "subtotal": data.get("subtotal", 0),
                "discount_amount": data.get("discount_amount", 0),
                "shipping_fee": data.get("shipping_fee", 0),
                "total": data.get("total", 0),
                "message": "Coupon hợp lệ với giỏ hàng hiện tại.",
            }
    except httpx.HTTPStatusError as e:
        return {"error": f"Lỗi API ({e.response.status_code}): {e.response.text[:200]}"}
    except Exception as e:
        return {"error": f"Không thể kiểm tra coupon: {str(e)}"}
COUPON_TOOL_DECLARATION = {
    "name": "validate_coupon",
    "description": (
        "Kiểm tra coupon và tính mức giảm bằng giỏ hàng thật của tài khoản đang đăng nhập. "
        "Không nhận tổng tiền do AI tự cung cấp."
    ),
    "parameters": {
        "type": "object",
        "properties": {"code": {"type": "string"}},
        "required": ["code"],
    },
}
