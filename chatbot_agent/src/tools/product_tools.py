"""Product tools for searching and inspecting products."""

from __future__ import annotations

import unicodedata

import httpx

from src.config import BACKEND_URL


def _normalize_search_text(value: object) -> str:
    text = unicodedata.normalize("NFD", str(value or "").casefold())
    return "".join(char for char in text if unicodedata.category(char) != "Mn")


def _product_relevance(product: dict, query: str) -> int:
    terms = _normalize_search_text(query).split()
    name = _normalize_search_text(product.get("name"))
    brand = _normalize_search_text(product.get("brand"))
    description = _normalize_search_text(product.get("description"))
    score = sum(
        (4 if term in name else 0)
        + (3 if term in brand else 0)
        + (1 if term in description else 0)
        for term in terms
    )
    return score + (5 if terms and name.startswith(terms[0]) else 0)


async def execute_search_products(
    query: str = "",
    min_price: float | None = None,
    max_price: float | None = None,
    thickness: str | None = None,
    brand: str | None = None,
    category: str | None = None,
    **_kwargs,
) -> dict:
    params: dict[str, object] = {"limit": 50, "searchScope": "catalog"}
    if query:
        params["search"] = query
    if min_price is not None:
        params["minPrice"] = min_price
    if max_price is not None:
        params["maxPrice"] = max_price
    if brand:
        params["brand"] = brand
    if category:
        params["category"] = category
    if thickness:
        params["search"] = (params.get("search", "") + f" {thickness}mm").strip()

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(f"{BACKEND_URL}/api/products/search", params=params)
            resp.raise_for_status()
            data = resp.json()
            products = data.get("data", [])
            if isinstance(products, dict):
                products = products.get("products", [])

            relaxed_match = False
            query_terms = query.strip().split()
            if (not isinstance(products, list) or not products) and len(query_terms) > 1:
                relaxed_params = {**params, "searchMode": "any"}
                relaxed_resp = await client.get(
                    f"{BACKEND_URL}/api/products/search", params=relaxed_params
                )
                relaxed_resp.raise_for_status()
                relaxed_data = relaxed_resp.json().get("data", [])
                products = (
                    relaxed_data.get("products", [])
                    if isinstance(relaxed_data, dict)
                    else relaxed_data
                )
                relaxed_match = bool(products)

            if not isinstance(products, list) or not products:
                return {
                    "found": False,
                    "message": (
                        f'Mình chưa tìm thấy sản phẩm khớp với "{query}". '
                        "Bạn thử kiểm tra lại tên hoặc cho mình thêm tiêu chí như loại sản phẩm, hãng và mức giá nhé."
                    ),
                }

            products.sort(key=lambda product: _product_relevance(product, query), reverse=True)
            simplified = []
            for product in products[:10]:
                simplified.append(
                    {
                        "product_id": str(product.get("_id", "")),
                        "name": product.get("name", ""),
                        "price": product.get("price", 0),
                        "salePrice": product.get("salePrice"),
                        "brand": product.get("brand", ""),
                        "stock": product.get("stock", 0),
                        "sizes": product.get("sizes") or [],
                        "specs": product.get("specs", {}),
                        "categories": [
                            c.get("name", c) if isinstance(c, dict) else c
                            for c in product.get("categories", [])
                        ],
                        "images": product.get("image", [])[:3],
                        "description": product.get("description", ""),
                    }
                )

            return {
                "found": True,
                "count": len(simplified),
                "products": simplified,
                "match_type": "related" if relaxed_match else "exact",
                "query": query,
            }
    except httpx.HTTPStatusError as e:
        return {"error": f"Lỗi API ({e.response.status_code}): {e.response.text[:200]}"}
    except Exception as e:
        return {"error": f"Không thể kết nối đến server: {str(e)}"}


async def execute_get_product_detail(product_id: str, **_kwargs) -> dict:
    if not product_id:
        return {"error": "product_id là bắt buộc."}
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(f"{BACKEND_URL}/api/products/{product_id}")
            resp.raise_for_status()
            data = resp.json()
            product = data.get("data", {})
            return {
                "product_id": str(product.get("_id", "")),
                "name": product.get("name", ""),
                "description": product.get("description", ""),
                "price": product.get("price", 0),
                "salePrice": product.get("salePrice"),
                "brand": product.get("brand", ""),
                "stock": product.get("stock", 0),
                "sizes": product.get("sizes") or [],
                "specs": product.get("specs", {}),
                "categories": [
                    c.get("name", c) if isinstance(c, dict) else c
                    for c in product.get("categories", [])
                ],
                "images": product.get("image", [])[:3],
            }
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return {"error": "Không tìm thấy sản phẩm với ID này."}
        return {"error": f"Lỗi API ({e.response.status_code})"}
    except Exception as e:
        return {"error": f"Không thể kết nối đến server: {str(e)}"}


async def execute_get_product_reviews(product_id: str, **_kwargs) -> dict:
    if not product_id:
        return {"error": "product_id là bắt buộc."}
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            rating_resp = await client.get(
                f"{BACKEND_URL}/api/reviews/rating/{product_id}"
            )
            rating_resp.raise_for_status()
            rating_data = rating_resp.json().get("data", {})

            review_resp = await client.get(
                f"{BACKEND_URL}/api/reviews/product/{product_id}"
            )
            review_resp.raise_for_status()
            reviews_raw = review_resp.json().get("data", {})
            reviews_list = reviews_raw if isinstance(reviews_raw, list) else reviews_raw.get("reviews", [])

            recent_reviews = []
            for review in reviews_list[:5]:
                if review.get("status") != "approved":
                    continue
                user = review.get("userId")
                recent_reviews.append(
                    {
                        "rating": review.get("rating"),
                        "comment": review.get("comment", "")[:200],
                        "user": user.get("name", "Ẩn danh") if isinstance(user, dict) else "Ẩn danh",
                    }
                )

            return {
                "average_rating": rating_data.get("avgRating", 0),
                "total_reviews": rating_data.get("totalReviews", 0),
                "rating_breakdown": rating_data.get("ratingBreakdown", {}),
                "recent_reviews": recent_reviews,
            }
    except httpx.HTTPStatusError as e:
        return {"error": f"Lỗi API ({e.response.status_code})"}
    except Exception as e:
        return {"error": f"Không thể lấy đánh giá: {str(e)}"}


PRODUCT_TOOL_DECLARATIONS = [
    {
        "name": "search_products",
        "description": (
            "Tìm kiếm và lọc sản phẩm Pickleball. Dùng khi khách hỏi về sản phẩm, giá, "
            "thương hiệu hoặc muốn mua thiết bị. Luôn phân loại mục đích tiếp theo bằng "
            "next_action: add_to_cart nếu khách nói muốn mua/đặt/thêm giỏ; view nếu chỉ xem, "
            "hỏi hoặc so sánh."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "min_price": {"type": "number"},
                "max_price": {"type": "number"},
                "thickness": {"type": "string"},
                "brand": {"type": "string"},
                "category": {"type": "string"},
                "next_action": {
                    "type": "string",
                    "enum": ["view", "add_to_cart"],
                    "description": "Hành động người dùng muốn thực hiện sau khi tìm.",
                },
                "requested_quantity": {
                    "type": "integer",
                    "minimum": 1,
                    "description": "Số lượng khách muốn mua, mặc định 1.",
                },
            },
            "required": ["next_action"],
        },
    },
    {
        "name": "get_product_detail",
        "description": "Lấy thông tin chi tiết đầy đủ của một sản phẩm theo ID.",
        "parameters": {
            "type": "object",
            "properties": {
                "product_id": {"type": "string"},
            },
            "required": ["product_id"],
        },
    },
    {
        "name": "get_product_reviews",
        "description": "Lấy đánh giá và điểm trung bình của sản phẩm.",
        "parameters": {
            "type": "object",
            "properties": {
                "product_id": {"type": "string"},
            },
            "required": ["product_id"],
        },
    },
]
