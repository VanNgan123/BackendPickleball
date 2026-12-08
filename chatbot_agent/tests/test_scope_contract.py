import csv
import unittest
import unicodedata
from pathlib import Path

from src.scope import (
    AGENT_DISPLAY_NAME,
    DISABLED_AGENT_TOOLS,
    ENABLED_AGENT_TOOLS,
    SENSITIVE_AGENT_TOOLS,
    SYSTEM_PROMPT,
)


ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = ROOT.parent


def flatten(text: str) -> str:
    """Bỏ dấu và hạ chữ thường, để kiểm tra nội dung prompt không phụ thuộc dấu."""
    decomposed = unicodedata.normalize(
        "NFD", text.replace("đ", "d").replace("Đ", "D")
    )
    stripped = "".join(
        ch for ch in decomposed if unicodedata.category(ch) != "Mn"
    )
    return stripped.lower()


class ScopeContractTest(unittest.TestCase):
    def test_enabled_tool_contract_is_exact(self):
        self.assertEqual(
            ENABLED_AGENT_TOOLS,
            (
                "search_knowledge_base",
                "search_products",
                "get_product_detail",
                "get_product_reviews",
                "get_my_cart",
                "add_to_cart",
                "update_cart_item",
                "validate_coupon",
                "estimate_shipping_fee",
                "get_my_orders",
                "get_order_detail",
                "preview_order_from_cart",
                "create_order_from_preview",
                "create_zalopay_payment_url",
            ),
        )
        self.assertEqual(
            SENSITIVE_AGENT_TOOLS,
            frozenset(
                {
                    "add_to_cart",
                    "update_cart_item",
                    "create_order_from_preview",
                    "create_zalopay_payment_url",
                }
            ),
        )
        self.assertTrue(set(ENABLED_AGENT_TOOLS).isdisjoint(DISABLED_AGENT_TOOLS))

    def test_registry_mentions_every_enabled_tool_and_no_disabled_tool(self):
        registry = (ROOT / "src" / "tools" / "__init__.py").read_text(encoding="utf-8")
        for tool_name in ENABLED_AGENT_TOOLS:
            self.assertIn(tool_name, registry)
        for tool_name in DISABLED_AGENT_TOOLS:
            self.assertNotIn(f'"{tool_name}":', registry)

    def test_prompt_separates_rag_from_live_data(self):
        normalized = flatten(SYSTEM_PROMPT)
        for keyword in ("rag", "gia", "ton kho", "gio hang", "don hang", "coupon"):
            self.assertIn(keyword, normalized)
        self.assertIn("preview_order_from_cart", normalized)
        self.assertIn("khong bao gio tu thanh toan", normalized)
        self.assertIn("khong huy don", normalized)
        self.assertIn("khong hoan tien", normalized)
        self.assertIn("khong goi api admin", normalized)

    def test_agent_identity_matches_rag_source_and_hides_internal_names(self):
        normalized = flatten(SYSTEM_PROMPT)
        self.assertIn("tro ly ai cua bach dang pickleball", normalized)
        self.assertNotIn("pham vi local v3", normalized)
        self.assertNotIn("# pickleball pro advisor", normalized)

        with (ROOT / "chatbot_data_pickleball.csv").open(
            "r", encoding="utf-8-sig", newline=""
        ) as handle:
            rows = {row["question"]: row["answer"] for row in csv.DictReader(handle)}

        identity_answer = rows["Chat là ai?"].lower()
        self.assertIn("bạch đằng pickleball", identity_answer)
        self.assertEqual(AGENT_DISPLAY_NAME, "Trợ lý AI của Bạch Đằng Pickleball")

        widget = (
            PROJECT_ROOT
            / "frontend_pickleball"
            / "src"
            / "components"
            / "ChatWidget"
            / "ChatWidget.tsx"
        ).read_text(encoding="utf-8")
        self.assertIn("Trợ lý AI của Bạch Đằng Pickleball", widget)
        self.assertNotIn("Pickleball Pro Advisor", widget)

    def test_prompt_does_not_require_confirmation_for_read_tools(self):
        normalized = flatten(SYSTEM_PROMPT)

        self.assertIn("tool chi doc", normalized)
        self.assertIn("khong can xin phep", normalized)
        self.assertIn("chi cac tool nam trong nhom thao tac nhay cam", normalized)

    def test_ui_advertises_only_safe_checkout_actions(self):
        widget = (
            PROJECT_ROOT
            / "frontend_pickleball"
            / "src"
            / "components"
            / "ChatWidget"
            / "ChatWidget.tsx"
        ).read_text(encoding="utf-8")
        service = (
            PROJECT_ROOT / "frontend_pickleball" / "src" / "services" / "agentService.ts"
        ).read_text(encoding="utf-8")
        self.assertIn("kiểm tra coupon", widget)
        self.assertIn("tính phí ship", widget)
        self.assertIn("không tự thanh toán, hủy đơn hay hoàn tiền", widget)
        self.assertIn("Mở ZaloPay để tự thanh toán", widget)
        self.assertIn("payment_url", service)
        self.assertIn("/agent/checkout/preview", service)
        self.assertNotIn("subtotal", service)

    def test_rag_source_describes_current_scope(self):
        with (ROOT / "chatbot_data_pickleball.csv").open(
            "r", encoding="utf-8-sig", newline=""
        ) as handle:
            rows = {row["question"]: row["answer"] for row in csv.DictReader(handle)}

        capabilities = rows["Chatbot này làm được gì?"].lower()
        self.assertIn("xác nhận", capabilities)
        self.assertIn("coupon", capabilities)
        self.assertIn("phí ship", capabilities)
        self.assertIn("tạo đơn", capabilities)
        self.assertIn("không tự thanh toán", capabilities)

        coupon_answer = rows["Mã giảm giá của tôi có hợp lệ không?"].lower()
        self.assertIn("giỏ hàng", coupon_answer)
        self.assertIn("backend", coupon_answer)
        cancel_answer = rows["Tôi muốn hủy đơn hàng thì làm sao?"].lower()
        self.assertIn("không hủy", cancel_answer)

    def test_rag_source_has_stable_question_answer_rows(self):
        with (ROOT / "chatbot_data_pickleball.csv").open(
            "r", encoding="utf-8-sig", newline=""
        ) as handle:
            source_rows = list(csv.DictReader(handle))
        self.assertGreater(len(source_rows), 500)
        self.assertTrue(all(row["question"].strip() for row in source_rows))
        self.assertTrue(all(row["answer"].strip() for row in source_rows))


if __name__ == "__main__":
    unittest.main()
