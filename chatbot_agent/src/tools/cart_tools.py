"""
tools/cart_tools.py — Các tool liên quan đến giỏ hàng
Yêu cầu JWT token của người dùng.
"""
import httpx
from src.config import BACKEND_URL

_AUTH_REQUIRED_MSG = {
    "error": "Bạn cần đăng nhập để thao tác với giỏ hàng. "
             "Vui lòng đăng nhập vào tài khoản của bạn trước."
}


def _auth_headers(user_token: str | None) -> dict:
    if not user_token:
        return {}
    token = user_token.replace("Bearer ", "").strip()
    return {"Authorization": f"Bearer {token}"}


def _backend_message(resp: httpx.Response, fallback: str) -> str:
    """Lay cau thong bao nghiep vu backend tra ve ({status, message})."""
    try:
        data = resp.json()
    except ValueError:
        return fallback
    message = data.get("message") if isinstance(data, dict) else None
    return message.strip() if isinstance(message, str) and message.strip() else fallback


def _cart_payload(product_id: str, quantity: int, size: str = "") -> dict:
    """Body gui len /api/cart. Chi kem `size` khi that su co, de san pham
    khong co size van gui dung dang cu."""
    payload = {"productId": product_id, "qty": quantity}
    cleaned = (size or "").strip()
    if cleaned:
        payload["size"] = cleaned
    return payload


async def execute_get_my_cart(user_token: str | None = None, **_kwargs) -> dict:
    """
    Lấy thông tin giỏ hàng hiện tại.
    Gọi GET /api/cart/me
    """
    if not user_token:
        return _AUTH_REQUIRED_MSG

    headers = _auth_headers(user_token)
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{BACKEND_URL}/api/cart/me",
                headers=headers,
            )
            if resp.status_code == 401:
                return {"error": "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại."}
            resp.raise_for_status()
            data = resp.json()
            cart = data.get("data", {})

            items = cart.get("items", [])
            if not items:
                return {"found": False, "message": "Giỏ hàng của bạn đang trống."}

            simplified_items = [
                {
                    "product_id": str(
                        item.get("productId", {}).get("_id", item.get("productId", ""))
                        if isinstance(item.get("productId"), dict)
                        else item.get("productId", "")
                    ),
                    "name": item.get("productId", {}).get("name", "Sản phẩm")
                            if isinstance(item.get("productId"), dict)
                            else "Sản phẩm",
                    "price": item.get("productId", {}).get("salePrice") or item.get("productId", {}).get("price", 0)
                             if isinstance(item.get("productId"), dict)
                             else 0,
                    "quantity": item.get("qty", 0),
                    "size": item.get("size", "") or "",
                }
                for item in items
            ]

            total = sum(i["price"] * i["quantity"] for i in simplified_items)
            return {
                "found": True,
                "item_count": len(simplified_items),
                "items": simplified_items,
                "estimated_total": total,
            }

    except httpx.HTTPStatusError as e:
        return {"error": f"Lỗi API ({e.response.status_code})"}
    except Exception as e:
        return {"error": f"Không thể lấy giỏ hàng: {str(e)}"}


async def execute_add_to_cart(
    product_id: str,
    quantity: int = 1,
    size: str = "",
    user_token: str | None = None,
    **_kwargs,
) -> dict:
    """
    Thêm sản phẩm vào giỏ hàng.
    Gọi POST /api/cart
    CHÚ Ý: Chỉ gọi sau khi người dùng đã xác nhận!
    """
    if not user_token:
        return _AUTH_REQUIRED_MSG
    if not product_id:
        return {"error": "product_id là bắt buộc."}
    if quantity <= 0:
        return {"error": "Số lượng phải lớn hơn 0."}

    headers = _auth_headers(user_token)
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{BACKEND_URL}/api/cart",
                json=_cart_payload(product_id, quantity, size),
                headers=headers,
            )
            if resp.status_code == 401:
                return {"error": "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại."}
            if resp.status_code == 400:
                # Backend tra loi ro neu san pham co size ma chua chon size
                err = resp.json().get("message", "Yêu cầu không hợp lệ")
                return {"error": err}
            resp.raise_for_status()
            size_note = f" (size {size.strip()})" if size and size.strip() else ""
            return {
                "success": True,
                "message": f"Đã thêm {quantity} sản phẩm{size_note} vào giỏ hàng thành công!",
            }
    except httpx.HTTPStatusError as e:
        return {"error": f"Lỗi API ({e.response.status_code}): {e.response.text[:200]}"}
    except Exception as e:
        return {"error": f"Không thể thêm vào giỏ hàng: {str(e)}"}


async def execute_update_cart_item(
    product_id: str,
    quantity: int,
    size: str = "",
    user_token: str | None = None,
    **_kwargs,
) -> dict:
    """
    Cập nhật số lượng sản phẩm trong giỏ hàng.
    Gọi PUT /api/cart
    CHÚ Ý: Chỉ gọi sau khi người dùng đã xác nhận!
    """
    if not user_token:
        return _AUTH_REQUIRED_MSG
    if not product_id:
        return {"error": "product_id là bắt buộc."}
    if quantity < 0:
        return {"error": "Số lượng không hợp lệ."}

    headers = _auth_headers(user_token)
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.put(
                f"{BACKEND_URL}/api/cart",
                json=_cart_payload(product_id, quantity, size),
                headers=headers,
            )
            if resp.status_code == 401:
                return {"error": "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại."}
            if resp.status_code == 400:
                # Backend tra loi nghiep vu ro rang (vd "San pham khong ton tai trong gio.").
                # Khong boc thanh "Loi API" de khach khong bi bao nham la loi he thong.
                return {"error": _backend_message(resp, "Không thể cập nhật giỏ hàng.")}
            resp.raise_for_status()
            if quantity == 0:
                return {
                    "success": True,
                    "message": "Đã xóa sản phẩm khỏi giỏ hàng.",
                }
            return {
                "success": True,
                "message": f"Đã cập nhật số lượng thành {quantity}.",
            }
    except httpx.HTTPStatusError as e:
        return {"error": f"Lỗi API ({e.response.status_code}): {e.response.text[:200]}"}
    except Exception as e:
        return {"error": f"Không thể cập nhật giỏ hàng: {str(e)}"}


# Provider-neutral Function Declarations
CART_TOOL_DECLARATIONS = [
    {
        "name": "get_my_cart",
        "description": (
            "Lấy thông tin giỏ hàng hiện tại của người dùng đang đăng nhập. "
            "Dùng khi khách hỏi về giỏ hàng, muốn xem những gì đang có trong giỏ."
        ),
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "add_to_cart",
        "description": (
            "Đề xuất thêm sản phẩm vào giỏ hàng. Khi người dùng nói muốn mua, đặt hoặc thêm "
            "sản phẩm, hãy gọi ngay với product_id và quantity; runtime sẽ tự hiển thị bước "
            "xác nhận và CHƯA thực thi ở lần gọi này. Cần lấy product_id từ search_products "
            "hoặc get_product_detail, tuyệt đối không tự bịa ID. "
            "Nếu sản phẩm có danh sách size (giày, áo, quần, tất, băng bảo vệ) thì BẮT BUỘC "
            "phải hỏi khách chọn size rồi mới gọi tool, và truyền đúng size khách chọn."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "product_id": {
                    "type": "string",
                    "description": "ID sản phẩm cần thêm vào giỏ hàng",
                },
                "quantity": {
                    "type": "integer",
                    "description": "Số lượng cần thêm (mặc định là 1)",
                },
                "size": {
                    "type": "string",
                    "description": (
                        "Size khách chọn, lấy đúng một giá trị trong danh sách sizes của sản phẩm "
                        "(vd '41' hoặc 'L'). Bỏ trống nếu sản phẩm không có size."
                    ),
                },
            },
            "required": ["product_id"],
        },
    },
    {
        "name": "update_cart_item",
        "description": (
            "Đề xuất cập nhật số lượng của một sản phẩm trong giỏ hàng. Khi người dùng yêu cầu "
            "đổi số lượng, hãy gọi ngay; runtime sẽ tự hiển thị bước xác nhận và CHƯA thực thi "
            "ở lần gọi này. Nếu quantity = 0, sản phẩm sẽ bị xóa khỏi giỏ."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "product_id": {
                    "type": "string",
                    "description": "ID sản phẩm cần cập nhật",
                },
                "quantity": {
                    "type": "integer",
                    "description": "Số lượng mới (0 = xóa khỏi giỏ)",
                },
                "size": {
                    "type": "string",
                    "description": (
                        "Size của dòng cần sửa, lấy từ get_my_cart. Bắt buộc khi giỏ có cùng "
                        "sản phẩm ở nhiều size, nếu không sẽ sửa nhầm dòng."
                    ),
                },
            },
            "required": ["product_id", "quantity"],
        },
    },
]
