"""Safe payment-link tool. It never performs or confirms a payment."""

from __future__ import annotations

import httpx

from src.config import BACKEND_URL


def _auth_headers(user_token: str | None) -> dict[str, str]:
    if not user_token:
        return {}
    token = user_token.replace("Bearer ", "").strip()
    return {"Authorization": f"Bearer {token}"}


async def execute_create_zalopay_payment_url(
    order_id: str,
    user_token: str | None = None,
    **_kwargs,
) -> dict:
    if not user_token:
        return {"error": "Bạn cần đăng nhập để tạo link ZaloPay."}
    if not order_id:
        return {"error": "order_id là bắt buộc."}

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{BACKEND_URL}/api/payments/zalopay/create-payment-url",
                json={"orderId": order_id},
                headers=_auth_headers(user_token),
            )
            if resp.status_code == 401:
                return {"error": "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại."}
            if resp.status_code in {400, 403, 404}:
                return {"error": resp.json().get("message", "Không thể tạo link ZaloPay.")}
            resp.raise_for_status()
            payload = resp.json()
            data = payload.get("data") or payload
            payment_url = data.get("paymentUrl") or data.get("order_url")
            if not payment_url:
                return {"error": "ZaloPay không trả về link thanh toán."}
            return {
                "order_id": order_id,
                "payment_url": payment_url,
                "message": "Đã tạo link ZaloPay. Người dùng tự hoàn tất thanh toán trên ZaloPay.",
            }
    except httpx.HTTPStatusError as e:
        return {"error": f"Lỗi API ({e.response.status_code}): {e.response.text[:200]}"}
    except Exception as e:
        return {"error": f"Không thể tạo link ZaloPay: {str(e)}"}


PAYMENT_TOOL_DECLARATION = {
    "name": "create_zalopay_payment_url",
    "description": (
        "Tạo link để người dùng tự thanh toán một đơn ZaloPay đã tồn tại. "
        "Tool không thanh toán, không hỏi OTP/PIN/thẻ và không đánh dấu đơn Paid."
    ),
    "parameters": {
        "type": "object",
        "properties": {"order_id": {"type": "string"}},
        "required": ["order_id"],
    },
}
