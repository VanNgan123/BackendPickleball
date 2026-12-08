import unittest

from src.agent_utils import (
    MODEL_PRODUCT_LIST_LIMIT,
    build_confirmation_payload,
    format_knowledge_context,
    format_structured_tool_result,
    contains_user_lookup_request,
    friendly_tool_error,
    is_confirmation_message,
    is_knowledge_question,
    is_rejection_message,
    parse_direct_action,
    short_order_code,
    slim_tool_result_for_model,
)
from src.agent import AgentRunner


class AgentUtilsTest(unittest.TestCase):
    def test_shipping_address_input_is_not_mistaken_for_profile_lookup(self):
        message = (
            "Tôi muốn mua 1 cây vợt đó, địa chỉ 17 Hoàng Thúc Trâm, "
            "Hải Châu, Đà Nẵng, sdt 0387023315"
        )

        self.assertFalse(contains_user_lookup_request(message))

    def test_account_contact_lookup_is_still_blocked(self):
        self.assertTrue(contains_user_lookup_request("Xem địa chỉ tài khoản của tôi"))
        self.assertTrue(contains_user_lookup_request("Số điện thoại của tôi là gì?"))

    def test_privacy_policy_question_is_not_blocked_as_profile_lookup(self):
        """Cau hoi ve chinh sach bao mat phai di tiep de tra kho tri thuc."""
        for message in (
            "Thông tin cá nhân của tôi có được bảo vệ không?",
            "Thong tin ca nhan cua toi co duoc bao ve khong?",
            "Cửa hàng bảo mật thông tin khách hàng như thế nào?",
            "Thông tin cá nhân của tôi có bị tiết lộ cho bên thứ ba không?",
        ):
            with self.subTest(message=message):
                self.assertFalse(contains_user_lookup_request(message))

    def test_confirmation_words(self):
        self.assertTrue(is_confirmation_message("xác nhận"))
        self.assertTrue(is_confirmation_message("OK"))
        self.assertFalse(is_confirmation_message("không"))

    def test_rejection_words(self):
        self.assertTrue(is_rejection_message("hủy"))
        self.assertTrue(is_rejection_message("No"))
        self.assertFalse(is_rejection_message("đồng ý"))

    def test_parse_direct_action(self):
        result = parse_direct_action(
            "__ACTION__:add_to_cart product_id=abc123 quantity=2"
        )
        self.assertIsNotNone(result)
        self.assertEqual(result["action"], "add_to_cart")
        self.assertEqual(result["args"]["product_id"], "abc123")
        self.assertEqual(result["args"]["quantity"], 2)

    def test_structured_cart_result_is_formatted_without_model(self):
        answer = format_structured_tool_result(
            "get_my_cart",
            {
                "found": True,
                "item_count": 1,
                "items": [{"name": "Vợt A", "quantity": 2}],
                "estimated_total": 1200000,
            },
        )
        self.assertIn("Vợt A × 2", answer)
        self.assertIn("1.200.000đ", answer)

    def test_product_search_result_remains_chainable_by_model(self):
        answer = format_structured_tool_result(
            "search_products",
            {
                "found": True,
                "match_type": "related",
                "query": "vợt spick",
                "count": 3,
                "products": [{"name": "Vợt A"}],
            },
        )

        self.assertIsNone(answer)

    def test_order_confirmation_hides_internal_token_and_shows_quote(self):
        payload = build_confirmation_payload(
            "create_order_from_preview",
            {"confirmation_token": "secret-token"},
            {
                "items": [{"name": "Vợt test", "quantity": 1}],
                "subtotal": 500000,
                "discount_amount": 50000,
                "shipping_fee": 30000,
                "total": 480000,
                "payment_method": "COD",
                "shipping_address": {
                    "fullName": "Nguyen Van A",
                    "phone": "0912345678",
                    "address": "123 Test",
                },
            },
        )

        self.assertNotIn("confirmation_token", payload["args"])
        self.assertNotIn("secret-token", payload["message"])
        self.assertIn("480.000đ", payload["message"])
        self.assertIn("Agent không tự thanh toán", payload["message"])


class KnowledgeRoutingTest(unittest.TestCase):
    def test_knowledge_and_policy_questions_use_rag(self):
        for message in (
            "Pickleball la mon gi?",
            "Luật kitchen trong Pickleball là gì?",
            "Chính sách đổi trả của cửa hàng như thế nào?",
            "Bong indoor va outdoor khac nhau ra sao?",
            "Cửa hàng có bảo hành vợt không?",
        ):
            with self.subTest(message=message):
                self.assertTrue(is_knowledge_question(message))

    def test_live_data_questions_never_forced_to_rag(self):
        """Giá, tồn kho, giỏ, đơn và coupon phải đi qua tool backend."""
        for message in (
            "Tim cho toi vot Pickleball Kamito",
            "Vợt Prova Hera Pro có giá bao nhiêu?",
            "Vot Leopard Wave X con bao nhieu cai?",
            "Xem giỏ hàng của tôi",
            "Tôi muốn xem đơn hàng của mình",
            "Mã giảm giá PICKLE10 có dùng được không?",
            "Thêm sản phẩm abc123 vào giỏ hàng số lượng 2",
            "San pham Adidas nao dang ban?",
        ):
            with self.subTest(message=message):
                self.assertFalse(is_knowledge_question(message))

    def test_policy_questions_are_routed_to_rag(self):
        """Cau hoi chinh sach phai tra RAG du co tu khoa don hang/thanh toan."""
        for message in (
            "Chính sách đổi trả của cửa hàng như thế nào?",
            "Thông tin cá nhân của tôi có được bảo vệ không?",
            "Cửa hàng có lưu thông tin thẻ của tôi không?",
            "Làm sao liên hệ hỗ trợ đơn hàng?",
            "Tôi có được kiểm tra hàng trước khi thanh toán COD không?",
            "Cửa hàng có xuất hóa đơn không?",
            "Cua hang co bao hanh vot Pickleball khong?",
        ):
            with self.subTest(message=message):
                self.assertTrue(is_knowledge_question(message))

    def test_knowledge_context_is_none_when_rag_has_nothing(self):
        self.assertIsNone(format_knowledge_context({"found": False}))
        self.assertIsNone(format_knowledge_context({"error": "hỏng"}))

    def test_knowledge_context_warns_against_inventing(self):
        context = format_knowledge_context(
            {"found": True, "results": [{"question": "q", "answer": "Phí ship 30.000đ"}]}
        )
        self.assertIn("Phí ship 30.000đ", context)
        self.assertIn("không tự bịa", context)


class ModelContextBudgetTest(unittest.TestCase):
    def _search_result(self, count: int) -> dict:
        return {
            "found": True,
            "count": count,
            "products": [
                {
                    "product_id": f"id-{i}",
                    "name": f"Vợt {i}",
                    "price": 1_000_000,
                    "salePrice": 900_000,
                    "brand": "Kamito",
                    "stock": 5,
                    "images": ["https://example.com/a.jpg"] * 3,
                    "description": "mô tả rất dài " * 40,
                    "specs": {
                        "Trọng lượng": "8.0 oz",
                        "Nguồn dữ liệu": "https://doi-thu.example.com/x",
                        "Tình trạng kho": "Còn hàng",
                    },
                }
                for i in range(count)
            ],
        }

    def test_search_result_sent_to_model_is_trimmed(self):
        slim = slim_tool_result_for_model("search_products", self._search_result(10))

        self.assertEqual(len(slim["products"]), MODEL_PRODUCT_LIST_LIMIT)
        self.assertEqual(slim["count"], MODEL_PRODUCT_LIST_LIMIT)
        first = slim["products"][0]
        self.assertNotIn("images", first)
        self.assertNotIn("description", first)
        self.assertEqual(first["price"], 1_000_000)
        self.assertEqual(first["stock"], 5)

    def test_stale_scraped_specs_are_removed(self):
        """Giá và tồn kho phải đến từ API, không từ specs cào về."""
        slim = slim_tool_result_for_model("search_products", self._search_result(1))
        specs = slim["products"][0]["specs"]

        self.assertIn("Trọng lượng", specs)
        self.assertNotIn("Nguồn dữ liệu", specs)
        self.assertNotIn("Tình trạng kho", specs)

    def test_product_detail_keeps_specs_and_short_description(self):
        slim = slim_tool_result_for_model(
            "get_product_detail",
            {
                "product_id": "abc",
                "name": "Vợt A",
                "price": 1_000,
                "stock": 2,
                "description": "x" * 1000,
                "specs": {"Độ dày": "16 mm"},
                "images": ["https://example.com/a.jpg"],
            },
        )

        self.assertEqual(slim["specs"], {"Độ dày": "16 mm"})
        self.assertLessEqual(len(slim["description"]), 300)
        self.assertNotIn("images", slim)


class ToolErrorMessageTest(unittest.TestCase):
    def test_business_messages_are_kept(self):
        for message in (
            "Mã coupon không hợp lệ hoặc không tồn tại",
            "Không tìm thấy sản phẩm với ID này.",
        ):
            with self.subTest(message=message):
                self.assertEqual(friendly_tool_error(message), message)

    def test_technical_errors_are_hidden_from_customers(self):
        for message in (
            "Lỗi API (400)",
            "Không thể kết nối đến server: timeout",
            "Không dùng được RAG local: file missing",
        ):
            with self.subTest(message=message):
                friendly = friendly_tool_error(message)
                self.assertNotIn("API", friendly)
                self.assertIn("thử lại sau", friendly)


class OrderDisplayTest(unittest.TestCase):
    """Don hang trong chat phai doc giong trang Don hang."""

    ORDERS = {
        "found": True,
        "total": 2,
        "orders": [
            {
                "order_id": "6a041481ca7f671933864778",
                "status": "Pending",
                "payment_status": "Unpaid",
                "payment_method": "COD",
                "total": 1040000,
                "created_at": "2026-11-24T05:12:33.123Z",
                "item_count": 2,
            },
            {
                "order_id": "6a041481ca7f67193386479c",
                "status": "Shipping",
                "payment_status": "Paid",
                "payment_method": "ZaloPay",
                "total": 450000,
                "created_at": "2026-11-20T09:01:00.000Z",
                "item_count": 1,
            },
        ],
    }

    def test_short_order_code_matches_orders_page(self):
        """Trang Don hang hien #{_id.slice(-8).toUpperCase()}."""
        self.assertEqual(short_order_code("6a041481ca7f671933864778"), "33864778")
        self.assertEqual(short_order_code("6a041481ca7f67193386479c"), "3386479C")
        self.assertEqual(short_order_code(None), "")

    def test_order_list_uses_vietnamese_labels(self):
        text = format_structured_tool_result("get_my_orders", self.ORDERS)
        self.assertIn("#33864778", text)
        self.assertIn("Chờ xác nhận", text)
        self.assertIn("Đang giao hàng", text)
        self.assertIn("2 sản phẩm", text)
        self.assertIn("24/11/2026", text)
        # Khong con de lo trang thai tieng Anh hay ObjectId day du
        self.assertNotIn("Pending", text)
        self.assertNotIn("Shipping", text)
        self.assertNotIn("6a041481ca7f671933864778", text)

    def test_order_detail_uses_vietnamese_labels(self):
        text = format_structured_tool_result(
            "get_order_detail",
            {
                "order_id": "6a041481ca7f671933864778",
                "status": "Confirmed",
                "payment_status": "Paid",
                "payment_method": "ZaloPay",
                "shipping_fee": 30000,
                "total": 1040000,
                "created_at": "2026-11-24T05:12:33.123Z",
            },
        )
        self.assertIn("Đơn #33864778", text)
        self.assertIn("Đã xác nhận", text)
        self.assertIn("Đã thanh toán", text)
        self.assertIn("Ví ZaloPay", text)
        self.assertNotIn("Confirmed", text)

    def test_empty_order_list_stays_honest(self):
        text = format_structured_tool_result(
            "get_my_orders", {"found": False, "total": 0, "orders": []}
        )
        self.assertEqual(text, "Bạn chưa có đơn hàng nào.")

    def test_bad_created_at_is_skipped_not_crashed(self):
        orders = {
            "found": True,
            "total": 1,
            "orders": [{"order_id": "abc12345678", "created_at": "khong-phai-ngay"}],
        }
        text = format_structured_tool_result("get_my_orders", orders)
        self.assertIn("#12345678", text)
        self.assertNotIn("đặt ngày", text)
        self.assertNotIn("khong-phai-ngay", text)

    def test_metadata_collects_order_ids_from_list(self):
        """get_my_orders tra ve orders[], khong co order_id o cap ngoai cung."""
        metadata = AgentRunner._extract_metadata(None, [("get_my_orders", self.ORDERS)])
        self.assertEqual(
            metadata["order_ids"],
            ["6a041481ca7f671933864778", "6a041481ca7f67193386479c"],
        )

    def test_metadata_order_ids_are_deduplicated(self):
        detail = {"order_id": "6a041481ca7f671933864778", "status": "Pending"}
        metadata = AgentRunner._extract_metadata(
            None, [("get_my_orders", self.ORDERS), ("get_order_detail", detail)]
        )
        self.assertEqual(
            metadata["order_ids"],
            ["6a041481ca7f671933864778", "6a041481ca7f67193386479c"],
        )

    def test_metadata_has_no_order_ids_when_nothing_found(self):
        metadata = AgentRunner._extract_metadata(None, [("get_my_cart", {"items": []})])
        self.assertNotIn("order_ids", metadata)


class ProductSizeTest(unittest.TestCase):
    """San pham co size: model phai nhin thay sizes va gio/xac nhan phai hien size."""

    def test_model_sees_available_sizes(self):
        """Model can biet con size nao de hoi khach, nen sizes khong duoc cat bo."""
        slim = slim_tool_result_for_model(
            "search_products",
            {
                "count": 1,
                "products": [
                    {
                        "product_id": "p1",
                        "name": "Giay Pickleball",
                        "price": 1000000,
                        "stock": 5,
                        "sizes": ["40", "41", "42"],
                        "image": ["/uploads/a.webp"],
                        "description": "x" * 900,
                    }
                ],
            },
        )
        self.assertEqual(slim["products"][0]["sizes"], ["40", "41", "42"])
        # Van phai cat anh va mo ta dai nhu cu
        self.assertNotIn("image", slim["products"][0])
        self.assertNotIn("description", slim["products"][0])

    def test_product_detail_keeps_sizes(self):
        slim = slim_tool_result_for_model(
            "get_product_detail",
            {"product_id": "p1", "name": "Giay", "sizes": ["S", "M"], "stock": 3},
        )
        self.assertEqual(slim["sizes"], ["S", "M"])

    def test_cart_shows_size_per_line(self):
        text = format_structured_tool_result(
            "get_my_cart",
            {
                "found": True,
                "item_count": 2,
                "estimated_total": 2000000,
                "items": [
                    {"name": "Giay A", "quantity": 1, "size": "41"},
                    {"name": "Vot B", "quantity": 1, "size": ""},
                ],
            },
        )
        self.assertIn("Giay A (size 41)", text)
        # San pham khong co size thi khong duoc them chu "size"
        self.assertIn("Vot B × 1", text)
        self.assertNotIn("Vot B (size", text)

    def test_order_confirmation_shows_size(self):
        payload = build_confirmation_payload(
            "create_order_from_preview",
            {"confirmation_token": "secret"},
            {
                "items": [
                    {"name": "Giay A", "qty": 1, "size": "41"},
                    {"name": "Bong B", "qty": 2, "size": ""},
                ],
                "subtotal": 1000000,
                "total": 1030000,
                "shipping_address": {"fullName": "A", "phone": "09"},
            },
        )
        self.assertIn("Giay A (size 41)", payload["message"])
        self.assertIn("Bong B × 2", payload["message"])
        self.assertNotIn("secret", payload["message"])


class CartPayloadTest(unittest.TestCase):
    """Body gui len /api/cart phai giu nguyen dang cu khi san pham khong co size."""

    def test_payload_omits_empty_size(self):
        from src.tools.cart_tools import _cart_payload

        self.assertEqual(_cart_payload("p1", 2), {"productId": "p1", "qty": 2})
        self.assertEqual(_cart_payload("p1", 2, ""), {"productId": "p1", "qty": 2})
        self.assertEqual(_cart_payload("p1", 2, "   "), {"productId": "p1", "qty": 2})

    def test_payload_includes_trimmed_size(self):
        from src.tools.cart_tools import _cart_payload

        self.assertEqual(
            _cart_payload("p1", 1, " 41 "), {"productId": "p1", "qty": 1, "size": "41"}
        )


if __name__ == "__main__":
    unittest.main()
