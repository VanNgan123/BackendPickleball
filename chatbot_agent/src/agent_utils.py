"""Utility helpers for the chatbot agent."""

from __future__ import annotations

import re
import shlex
import unicodedata
from datetime import datetime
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

# Cau hoi ve CHINH SACH bao mat khong phai la yeu cau tra cuu ho so.
# Vd "Thong tin ca nhan cua toi co duoc bao ve khong?" -> phai tra RAG, khong chan.
PRIVACY_POLICY_PATTERNS = (
    "co duoc bao ve",
    "có được bảo vệ",
    "co duoc bao mat",
    "có được bảo mật",
    "co an toan",
    "có an toàn",
    "chinh sach bao mat",
    "chính sách bảo mật",
    "quyen rieng tu",
    "quyền riêng tư",
    "co bi tiet lo",
    "có bị tiết lộ",
    "co chia se cho",
    "có chia sẻ cho",
    "bao ve nhu the nao",
    "bảo vệ như thế nào",
    "bao mat nhu the nao",
    "bảo mật như thế nào",
    "bao mat thong tin",
    "bảo mật thông tin",
    "bao ve thong tin",
    "bảo vệ thông tin",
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
    if any(pattern in text for pattern in PRIVACY_POLICY_PATTERNS):
        return False
    return any(pattern in text for pattern in USER_INFO_PATTERNS)


def contains_order_lookup_request(value: str | None) -> bool:
    text = normalize_text(value)
    return any(pattern in text for pattern in ORDER_LOOKUP_PATTERNS)


def is_confirmation_message(value: str | None) -> bool:
    return normalize_text(value) in CONFIRMATION_WORDS


def is_rejection_message(value: str | None) -> bool:
    return normalize_text(value) in REJECTION_WORDS


_SIZE_CHOICE_FILLERS = {
    "xac", "nhan", "confirm", "ok", "oke", "dong", "y", "chon", "lay", "size", "sz",
    "co", "cho", "minh", "toi", "em", "nhe", "nha", "di", "giay", "ao", "quan", "so",
}


def normalize_size_options(raw: Any) -> list[str]:
    """Danh sach size hop le cua san pham (bo phan tu rong, giu thu tu)."""
    if not isinstance(raw, list):
        return []
    seen: list[str] = []
    for item in raw:
        text = str(item or "").strip()
        if text and text not in seen:
            seen.append(text)
    return seen


def parse_size_choice(message: str | None, options: list[str]) -> str | None:
    """Nhan dien khach chon size: "41", "size 41", "xác nhận size 41", "M".

    Chi tra ve size khi tin nhan chua DUNG MOT size trong danh sach va khong co
    noi dung la khac, de khong hieu nham mot cau hoi binh thuong thanh lua chon.
    """
    lookup = {opt.lower(): opt for opt in normalize_size_options(options)}
    if not lookup:
        return None
    text = _strip_accents(normalize_text(message))
    tokens = re.findall(r"[a-z0-9]+", text)
    chosen = {token for token in tokens if token in lookup}
    rest = [t for t in tokens if t not in lookup and t not in _SIZE_CHOICE_FILLERS]
    if len(chosen) == 1 and not rest:
        return lookup[chosen.pop()]
    return None


_CHECKOUT_PATTERNS = (
    "mua ngay", "mua luon", "dat hang", "dat don", "chot don", "len don", "checkout",
    "tien hanh thanh toan", "nhap thong tin", "dien thong tin", "bang nhap",
    "form dat hang", "bieu mau dat hang", "thong tin giao hang",
)
_CHECKOUT_QUESTION_MARKERS = (
    "?", " nao", " gi", "the nao", "bao lau", "huong dan", "lam sao", "cach ",
    "chinh sach", "co duoc khong", "phuong thuc",
)


def is_checkout_request(value: str | None) -> bool:
    """Khach muon dat hang ngay ("mua ngay", "đặt hàng", "cho tôi bảng nhập thông tin").

    Cau hoi ve cach dat hang / phuong thuc thanh toan van de cho RAG/LLM tra loi.
    """
    text = _strip_accents(normalize_text(value))
    if not text or text.startswith("__action__"):
        return False
    if any(marker in f" {text}" for marker in _CHECKOUT_QUESTION_MARKERS):
        return False
    return any(pattern in text for pattern in _CHECKOUT_PATTERNS)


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


# ── Ngân sách ngữ cảnh (num_ctx) ────────────────────────────────────────────
# Kết quả tool đầy đủ vẫn đi về frontend qua extract_product_cards (ảnh, mô tả,
# specs dùng để vẽ thẻ sản phẩm). Chỉ bản rút gọn dưới đây mới được nạp vào
# cửa sổ ngữ cảnh của model, vì ảnh và mô tả dài không giúp model trả lời giá,
# tồn kho hay tên sản phẩm mà lại chiếm phần lớn số token.
MODEL_PRODUCT_LIST_LIMIT = 4
_MODEL_PRODUCT_FIELDS = (
    "product_id", "name", "price", "salePrice", "brand", "stock", "sizes",
)
_MODEL_DESCRIPTION_CHARS = 300
_MODEL_SPEC_VALUE_CHARS = 80


# specs đến từ dữ liệu cào nên có thể đã cũ. Giá và tồn kho bắt buộc phải lấy
# từ API hiện tại (AGENT_SCOPE.md), vì vậy loại các khóa này trước khi đưa cho
# model, tránh việc model khẳng định "còn hàng" hay một mức giá đã lỗi thời.
_STALE_SPEC_KEYWORDS = ("tinh trang", "gia ban", "muc gia", "nguon", "danh muc")


def _strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _clean_specs_for_model(specs: Any) -> dict[str, str]:
    """Bỏ URL nguồn và các khóa giá/tồn kho đã cũ khỏi specs gửi cho model."""
    if not isinstance(specs, dict):
        return {}
    cleaned: dict[str, str] = {}
    for key, value in specs.items():
        text = str(value)
        if "http://" in text or "https://" in text:
            continue
        normalized_key = _strip_accents(normalize_text(str(key)))
        if any(keyword in normalized_key for keyword in _STALE_SPEC_KEYWORDS):
            continue
        cleaned[str(key)] = text[:_MODEL_SPEC_VALUE_CHARS]
    return cleaned


def _slim_product_for_model(
    product: Any, *, keep_specs: bool, keep_description: bool
) -> Any:
    if not isinstance(product, dict):
        return product
    slim: dict[str, Any] = {
        key: product.get(key) for key in _MODEL_PRODUCT_FIELDS if key in product
    }
    if keep_specs:
        specs = _clean_specs_for_model(product.get("specs"))
        if specs:
            slim["specs"] = specs
    if keep_description:
        description = str(product.get("description") or "").strip()
        if description:
            slim["description"] = description[:_MODEL_DESCRIPTION_CHARS]
    return slim


def slim_tool_result_for_model(tool_name: str, tool_result: Any) -> Any:
    """Rút gọn kết quả tool trước khi nạp vào ngữ cảnh của model."""
    if not isinstance(tool_result, dict):
        return tool_result

    if tool_name == "preview_order_from_cart":
        # Token xác nhận chỉ được giữ nội bộ, không bao giờ đưa cho model.
        return {
            key: value
            for key, value in tool_result.items()
            if key != "confirmation_token"
        }

    products = tool_result.get("products")
    if isinstance(products, list):
        slim = dict(tool_result)
        kept = products[:MODEL_PRODUCT_LIST_LIMIT]
        slim["products"] = [
            _slim_product_for_model(product, keep_specs=True, keep_description=False)
            for product in kept
        ]
        if "count" in slim:
            slim["count"] = len(kept)
        if len(products) > len(kept):
            # Giao diện vẫn hiển thị đủ thẻ sản phẩm, nên model không được nói
            # đây là toàn bộ sản phẩm của cửa hàng.
            slim["note"] = (
                "Đây là các sản phẩm phù hợp nhất, cửa hàng còn sản phẩm khác. "
                "Không khẳng định đây là toàn bộ."
            )
        return slim

    if tool_name == "get_product_detail" and tool_result.get("product_id"):
        return _slim_product_for_model(
            tool_result, keep_specs=True, keep_description=True
        )

    return tool_result


# ── Thông báo lỗi ───────────────────────────────────────────────────────────
# Lỗi nghiệp vụ (vd "Mã coupon không hợp lệ") là câu trả lời hữu ích nên giữ
# nguyên. Lỗi kỹ thuật thì không được hiển thị cho khách.
_TECHNICAL_ERROR_HINTS = (
    "loi api", "khong the ket noi", "rag local", "timeout", "http",
    "product_id", "order_id", "tham so", "traceback", "connection",
    "status code", "json", "parse",
)
_FRIENDLY_TOOL_ERROR = (
    "Xin lỗi, mình chưa lấy được dữ liệu từ hệ thống lúc này. "
    "Bạn thử lại sau ít phút hoặc kiểm tra trực tiếp trên website giúp mình nhé."
)


def friendly_tool_error(raw_error: Any) -> str:
    """Giữ thông báo nghiệp vụ, thay thế lỗi kỹ thuật bằng câu thân thiện."""
    text = str(raw_error or "").strip()
    if not text:
        return _FRIENDLY_TOOL_ERROR
    normalized = _strip_accents(normalize_text(text))
    if any(hint in normalized for hint in _TECHNICAL_ERROR_HINTS):
        return _FRIENDLY_TOOL_ERROR
    return text


# ── Định tuyến RAG ──────────────────────────────────────────────────────────
# Model 4B thường trả lời câu hỏi kiến thức theo trí nhớ thay vì gọi RAG, dẫn
# tới sai luật chơi và bịa chính sách. Với các câu hỏi dưới đây, runtime sẽ
# tra RAG trước rồi đưa kết quả vào ngữ cảnh.
#
# QUAN TRỌNG: giá, tồn kho, giỏ hàng, đơn hàng và coupon KHÔNG bao giờ được lấy
# từ RAG (AGENT_SCOPE.md), nên nếu câu hỏi có dấu hiệu dữ liệu động thì bỏ qua
# bước này để model tự gọi tool backend.
_LIVE_DATA_HINTS = (
    "gia bao nhieu", "bao nhieu tien", "gia cua", "gia hien tai", "gia khuyen mai",
    "ton kho", "con hang", "het hang", "con bao nhieu", "so luong",
    "gio hang", "don hang", "dat hang", "mua ", "them vao gio", "thanh toan",
    "zalopay", "coupon", "ma giam", "giam gia", "khuyen mai", "sale",
    "tim ", "tim kiem", "goi y", "tu van", "san pham nao", "co san pham",
    "review", "danh gia", "thong so", "specs",
)
_KNOWLEDGE_HINTS = (
    "la gi", "la mon gi", "luat", "quy dinh", "ky thuat", "cach choi", "cach danh",
    "dink", "serve", "giao bong", "kitchen", "non-volley", "vung bep",
    "khac nhau", "khac gi", "the nao", "nhu the nao", "tai sao", "vi sao",
    "chinh sach", "doi tra", "bao hanh", "hoa don", "giao hang", "van chuyen",
    "phi ship", "phi van chuyen", "bao mat", "ho tro", "lien he", "chi nhanh",
    "co nen", "nen chon", "huong dan", "uu diem", "nhuoc diem",
)


# Cau hoi chinh sach ro rang: phai tra RAG DU co chua tu khoa du lieu dong.
# Vd "Lam sao lien he ho tro don hang?" chua "don hang" nhung la cau hoi chinh sach,
# khong phai yeu cau doc don hang that. Thieu buoc nay, model tra loi khong co
# ngu canh va de bia ra quy dinh.
_POLICY_OVERRIDE_HINTS = (
    "chinh sach", "doi tra", "bao hanh", "xuat hoa don",
    "thong tin ca nhan", "quyen rieng tu", "co duoc bao ve",
    "bao mat thong tin", "bao ve thong tin", "luu thong tin the",
    "lien he ho tro", "kenh ho tro", "hotline",
    "kiem tra hang truoc khi",
)


def is_knowledge_question(message: str | None) -> bool:
    """Câu hỏi nên tra RAG trước, và chắc chắn không phải câu hỏi dữ liệu động."""
    text = _strip_accents(normalize_text(message))
    if not text:
        return False
    if any(hint in text for hint in _POLICY_OVERRIDE_HINTS):
        return True
    if any(hint in text for hint in _LIVE_DATA_HINTS):
        return False
    return any(hint in text for hint in _KNOWLEDGE_HINTS)


def format_knowledge_context(rag_result: Any, limit: int = 3) -> str | None:
    """Gói kết quả RAG thành đoạn ngữ cảnh ngắn cho model."""
    if not isinstance(rag_result, dict) or not rag_result.get("found"):
        return None
    results = rag_result.get("results")
    if not isinstance(results, list) or not results:
        return None
    lines = []
    for item in results[:limit]:
        if not isinstance(item, dict):
            continue
        answer = str(item.get("answer") or "").strip()
        if answer:
            lines.append(f"- {answer}")
    if not lines:
        return None
    return (
        "Trích từ kho tri thức của cửa hàng. Hãy trả lời dựa trên những ý này, "
        "diễn đạt lại cho tự nhiên. Nếu không có ý nào trả lời được câu hỏi thì "
        "nói rõ là chưa có thông tin, tuyệt đối không tự bịa:\n" + "\n".join(lines)
    )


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
    def _line(item: dict[str, Any]) -> str:
        size = str(item.get("size") or "").strip()
        size_note = f" (size {size})" if size else ""
        return f"- {item.get('name', 'Sản phẩm')}{size_note} × {item.get('quantity', 0)}"

    lines = [_line(item) for item in items[:5] if isinstance(item, dict)]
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


# Nhan tieng Viet phai khop trang Don hang
# (frontend_pickleball/src/pages/Orders/index.tsx: STATUS_CONFIG, getPaymentBadge)
# de khach doc trong chat va trong trang Don hang thay cung mot cach goi.
ORDER_STATUS_LABELS = {
    "Pending": "Chờ xác nhận",
    "Confirmed": "Đã xác nhận",
    "Shipping": "Đang giao hàng",
    "Completed": "Hoàn thành",
    "Cancelled": "Đã hủy",
}
PAYMENT_METHOD_LABELS = {
    "COD": "Thanh toán khi nhận hàng",
    "ZaloPay": "Ví ZaloPay",
}
PAYMENT_STATUS_LABELS = {
    "Unpaid": "Chưa thanh toán",
    "Paid": "Đã thanh toán",
    "Failed": "Thanh toán thất bại",
    "Refunded": "Đã hoàn tiền",
}


def _order_status_label(value: Any) -> str:
    text = str(value or "").strip()
    return ORDER_STATUS_LABELS.get(text, text)


def short_order_code(order_id: Any) -> str:
    """Ma don ngan giong trang Don hang: 8 ky tu cuoi, in hoa."""
    text = str(order_id or "").strip()
    return text[-8:].upper() if text else ""


def _format_order_date(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return ""
    return parsed.strftime("%d/%m/%Y")


def _format_orders(result: dict[str, Any]) -> str:
    orders = [order for order in (result.get("orders") or []) if isinstance(order, dict)]
    if not orders:
        return "Bạn chưa có đơn hàng nào."

    lines = []
    for order in orders[:5]:
        parts = [
            f"#{short_order_code(order.get('order_id'))}",
            _order_status_label(order.get("status")),
        ]
        item_count = order.get("item_count")
        if item_count:
            parts.append(f"{item_count} sản phẩm")
        parts.append(_format_vnd(order.get("total", 0)))
        order_date = _format_order_date(order.get("created_at"))
        if order_date:
            parts.append(f"đặt ngày {order_date}")
        lines.append("- " + " · ".join(part for part in parts if part))

    total = result.get("total", len(orders))
    header = f"Bạn có {total} đơn hàng:"
    if total > len(lines):
        lines.append(f"- và {total - len(lines)} đơn khác, xem đầy đủ ở trang Đơn hàng.")
    return "\n".join([header, *lines])


def _format_order_detail(result: dict[str, Any]) -> str:
    method = str(result.get("payment_method") or "").strip()
    payment = PAYMENT_STATUS_LABELS.get(
        str(result.get("payment_status") or "").strip(),
        str(result.get("payment_status") or "").strip(),
    )
    if method:
        payment = f"{payment} ({PAYMENT_METHOD_LABELS.get(method, method)})"

    lines = [
        f"Đơn #{short_order_code(result.get('order_id'))}",
        f"- Trạng thái: {_order_status_label(result.get('status'))}",
        f"- Thanh toán: {payment}",
    ]
    order_date = _format_order_date(result.get("created_at"))
    if order_date:
        lines.append(f"- Ngày đặt: {order_date}")
    if result.get("shipping_fee"):
        lines.append(f"- Phí vận chuyển: {_format_vnd(result.get('shipping_fee'))}")
    if result.get("discount_amount"):
        lines.append(f"- Giảm giá: {_format_vnd(result.get('discount_amount'))}")
    lines.append(f"- Tổng cộng: {_format_vnd(result.get('total', 0))}")
    return "\n".join(lines)


STRUCTURED_TOOL_FORMATTERS = {
    "search_products": _format_product_search,
    "get_product_detail": _format_product_detail,
    "get_product_reviews": _format_product_reviews,
    "get_my_cart": _format_cart,
    "validate_coupon": _format_coupon,
    "estimate_shipping_fee": _format_shipping,
    "get_my_orders": _format_orders,
    "get_order_detail": _format_order_detail,
}


# Cau hoi TU VAN ve san pham: khach can loi giai thich, so sanh, ly do chon.
# Voi nhung cau nay phai de model viet cau tra loi, khong dung cau dung san
# tu _format_product_search (chi la mot dong dan vao danh sach san pham).
# Cau TRA CUU thuan ("vot Joola", "gia vot Prova", "con hang khong") thi dung
# ban dung san se nhanh hon mot luot goi model va khong co nguy co sai gia.
_ADVISORY_PRODUCT_HINTS = (
    "tu van", "nen mua", "nen chon", "nen lay", "minh nen", "toi nen",
    "phu hop", "hop voi", "cho nguoi moi", "nguoi moi bat dau", "trinh do",
    "so sanh", "khac nhau", "khac gi", "cai nao", "loai nao", "mau nao",
    "goi y", "recommend", "co tot khong", "tot khong", "co nen",
    "uu diem", "nhuoc diem", "danh gia the nao",
)

# Cau hoi co y dinh lam tiep sau khi tim (mua, them gio, ap ma, hoi ship, chon
# size...): model can goi them tool hoac hoi lai khach, nen khong duoc dung lai
# o cau dung san. Nhan nham o day chi lam mat phan tang toc, khong lam sai.
_FOLLOWUP_INTENT_HINTS = (
    "mua", "dat hang", "dat mua", "dat cho", "them vao", "vao gio", "gio hang",
    "ma giam", "coupon", "voucher", "khuyen mai", "phi ship", "ship ve",
    "van chuyen", "giao hang", "size", "thanh toan", "zalopay", "cod",
)

# Mac dinh ket qua cac tool nay duoc de model xu ly tiep (tim kiem thuong la
# buoc 1 cua mot chuoi). Chi vong lap Agent moi duoc bat search_is_final, sau khi
# da kiem tra next_action va noi dung cau hoi.
_ADVISORY_SENSITIVE_TOOLS = ("search_products",)


# Khach muon doi/xoa mot dong trong gio. Neu model goi get_my_cart truoc de lay
# ID that thi phai de model di tiep toi update_cart_item, khong dung lai o cau
# liet ke gio dung san (truoc day khach hoi "doi so luong" lai nhan ve danh sach gio).
_CART_CHANGE_VERBS = ("doi", "sua", "cap nhat", "tang", "giam", "chinh", "dat lai", "de lai")
_CART_REMOVE_HINTS = (
    "xoa khoi gio", "bo khoi gio", "xoa san pham", "bo san pham", "xoa mon", "bo mon",
)
_QTY_TARGET_RE = re.compile(r"(thanh|len|xuong|con) ?[0-9]+")


def is_cart_change_request(message: str | None) -> bool:
    """Khách muốn đổi số lượng hoặc xóa sản phẩm trong giỏ."""
    text = _strip_accents(normalize_text(message))
    if not text:
        return False
    words = f" {text} "
    if any(hint in text for hint in _CART_REMOVE_HINTS):
        return True
    if (" xoa " in words or " bo " in words) and ("khoi gio" in text or "trong gio" in text):
        return True
    has_verb = any(f" {verb} " in words for verb in _CART_CHANGE_VERBS)
    return has_verb and ("so luong" in text or bool(_QTY_TARGET_RE.search(text)))


def is_advisory_product_question(message: str | None) -> bool:
    """Câu hỏi cần model giải thích hoặc làm tiếp, không trả lời bằng câu dựng sẵn."""
    text = _strip_accents(normalize_text(message))
    if not text:
        return False
    return any(hint in text for hint in _ADVISORY_PRODUCT_HINTS) or any(
        hint in text for hint in _FOLLOWUP_INTENT_HINTS
    )


def format_structured_tool_result(
    tool_name: str,
    result: Any,
    search_is_final: bool = False,
) -> str | None:
    """Use a formatter registry after the model has already selected a tool."""
    if not isinstance(result, dict):
        return None
    if result.get("error"):
        return str(result["error"])
    if result.get("found") is False and result.get("message"):
        return str(result["message"])
    if tool_name in _ADVISORY_SENSITIVE_TOOLS and not search_is_final:
        return None
    formatter = STRUCTURED_TOOL_FORMATTERS.get(tool_name, lambda _result: None)
    return formatter(result)


# ── Xác định dòng giỏ hàng cần sửa ─────────────────────────────────────────
# Bo nho hoi thoai chi luu chu, khong luu ket qua tool, nen o luot sau model
# khong con ID that va hay tu bia (vd "PJ758A" tu ten "Bo dau goi PJ 758A").
# Truoc khi hoi xac nhan update_cart_item, runtime doi chieu voi gio that.
_OBJECT_ID_RE = re.compile(r"^[0-9a-f]{24}$")


def _compact(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", _strip_accents(normalize_text(str(value or ""))))


def resolve_cart_line(
    items: list[dict[str, Any]],
    product_id: Any,
    size: Any = "",
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Tìm đúng một dòng trong giỏ. Trả (dòng, các dòng ứng viên).

    Thứ tự: khớp ID (kèm size nếu có) -> giỏ chỉ có 1 dòng -> tên chứa chuỗi
    model đưa ra. Không chắc chắn thì trả None để hỏi lại khách, không đoán.
    """
    lines = [item for item in items or [] if isinstance(item, dict)]
    wanted_id = str(product_id or "").strip()
    wanted_size = str(size or "").strip()

    by_id = [line for line in lines if str(line.get("product_id") or "") == wanted_id]
    if wanted_size:
        by_size = [line for line in by_id if str(line.get("size") or "") == wanted_size]
        by_id = by_size or by_id
    if len(by_id) == 1:
        return by_id[0], by_id
    if len(by_id) > 1:
        return None, by_id
    if len(lines) == 1:
        return lines[0], lines

    hint = _compact(wanted_id)
    if len(hint) >= 3 and not _OBJECT_ID_RE.match(wanted_id.lower()):
        by_name = [line for line in lines if hint in _compact(line.get("name"))]
        if wanted_size:
            by_name = [
                line for line in by_name if str(line.get("size") or "") == wanted_size
            ] or by_name
        if len(by_name) == 1:
            return by_name[0], by_name
        if by_name:
            return None, by_name
    return None, lines


def _cart_line_label(line: dict[str, Any]) -> str:
    size = str(line.get("size") or "").strip()
    size_note = f" (size {size})" if size else ""
    return f"{line.get('name', 'Sản phẩm')}{size_note}"


def cart_line_choice_message(candidates: list[dict[str, Any]]) -> str:
    """Hỏi lại khách khi chưa xác định được dòng cần sửa."""
    lines = [
        f"- {_cart_line_label(line)} × {line.get('quantity', 0)}"
        for line in candidates[:10]
    ]
    return "\n".join(
        [
            "Mình chưa xác định được sản phẩm cần đổi số lượng. Giỏ hàng của bạn đang có:",
            *lines,
            "Bạn muốn đổi số lượng sản phẩm nào, thành bao nhiêu?",
        ]
    )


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
    elif tool_name == "update_cart_item" and context:
        new_qty = args.get("quantity", 0)
        label = _cart_line_label(context)
        if new_qty == 0:
            message = f"Xóa {label} khỏi giỏ hàng?"
        else:
            message = (
                f"Đổi số lượng {label} từ {context.get('quantity', 0)} "
                f"thành {new_qty}?"
            )
    elif tool_name == "create_order_from_preview" and context:
        def _confirm_line(item: dict[str, Any]) -> str:
            size = str(item.get("size") or "").strip()
            size_note = f" (size {size})" if size else ""
            qty = item.get("quantity", item.get("qty", 0))
            return f"- {item.get('name', 'Sản phẩm')}{size_note} × {qty}"

        item_lines = [
            _confirm_line(item)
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
            (
                "Đơn chỉ gồm các sản phẩm bạn đã chọn trong cuộc trò chuyện; "
                "các sản phẩm khác vẫn giữ nguyên trong giỏ."
                if context.get("scope") == "selected"
                else ""
            ),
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
