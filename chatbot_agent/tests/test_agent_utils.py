import unittest

from src.agent_utils import (
    build_confirmation_payload,
    format_structured_tool_result,
    contains_user_lookup_request,
    is_confirmation_message,
    is_rejection_message,
    parse_direct_action,
)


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


if __name__ == "__main__":
    unittest.main()
