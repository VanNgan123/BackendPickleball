"""Duong tat tra loi tim kiem san pham ma khong goi model lan hai.

Chi duoc di duong tat khi: model danh dau next_action="view", cau hoi khong phai
tu van, va khong co y dinh lam tiep (mua, gio hang, ma giam, ship, size...).
Moi truong hop con lai phai giu hanh vi cu: de model viet cau tra loi.
"""
import unittest

from src.agent import AgentRunner
from src.agent_utils import format_structured_tool_result, is_advisory_product_question
from src.llm_provider import LLMResponse, ToolCall
from src.memory import ConversationMemory

MODEL_ANSWER = "MODEL_DA_VIET_CAU_TRA_LOI"


class SequenceProvider:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    async def generate(self, **kwargs):
        self.requests.append(kwargs)
        return self.responses.pop(0)


def _search_result(count=2, match_type="exact"):
    return {
        "found": True,
        "count": count,
        "match_type": match_type,
        "query": "vợt joola",
        "products": [
            {
                "product_id": f"p{i}",
                "name": f"Vợt Joola {i}",
                "price": 2500000,
                "stock": 5,
                "sizes": [],
                "images": [f"/uploads/joola-{i}.webp"],
                "description": "Mô tả dài " * 20,
            }
            for i in range(count)
        ],
    }


class SearchShortcutLoopTest(unittest.IsolatedAsyncioTestCase):
    async def _run(self, message, args, result=None):
        provider = SequenceProvider(
            [
                LLMResponse(
                    tool_calls=[ToolCall(name="search_products", args=args, call_id="s1")],
                    assistant_message={"role": "assistant", "content": ""},
                ),
                LLMResponse(text=MODEL_ANSWER),
            ]
        )
        runner = AgentRunner.__new__(AgentRunner)
        runner.memory = ConversationMemory()
        runner._provider = provider
        payload = result if result is not None else _search_result()

        async def execute(name, _args, _token):
            return payload

        runner._execute_tool = execute
        response = await runner.chat(
            session_id="shortcut",
            owner_key="anonymous:shortcut",
            user_message=message,
        )
        return response, provider

    async def test_lookup_answers_without_second_model_call(self):
        response, provider = await self._run(
            "vợt Joola giá bao nhiêu", {"query": "vợt joola", "next_action": "view"}
        )
        self.assertEqual(len(provider.requests), 1)
        self.assertIn("Mình tìm thấy 2 sản phẩm", response["answer"])
        # Frontend van nhan ban day du (anh, product_id) qua extract_product_cards
        self.assertEqual(len(response["products"]), 2)
        self.assertEqual(response["products"][0]["product_id"], "p0")
        self.assertTrue(response["products"][0].get("image"))

    async def test_related_match_explains_it_is_not_exact(self):
        response, provider = await self._run(
            "vợt spick",
            {"query": "vợt spick", "next_action": "view"},
            _search_result(count=3, match_type="related"),
        )
        self.assertEqual(len(provider.requests), 1)
        self.assertIn("chưa thấy sản phẩm khớp hoàn toàn", response["answer"])

    async def test_advisory_question_still_uses_model(self):
        response, provider = await self._run(
            "tư vấn vợt Joola cho người mới", {"query": "joola", "next_action": "view"}
        )
        self.assertEqual(len(provider.requests), 2)
        self.assertEqual(response["answer"], MODEL_ANSWER)

    async def test_add_to_cart_with_several_matches_keeps_model_chain(self):
        response, provider = await self._run(
            "thêm vợt Joola vào giỏ",
            {"query": "joola", "next_action": "add_to_cart"},
        )
        self.assertEqual(len(provider.requests), 2)
        self.assertEqual(response["answer"], MODEL_ANSWER)

    async def test_purchase_intent_overrides_wrong_view_label(self):
        # Model 4B co the danh nham next_action; cau co chu "mua" phai qua model
        response, provider = await self._run(
            "mình muốn mua vợt Joola", {"query": "joola", "next_action": "view"}
        )
        self.assertEqual(len(provider.requests), 2)
        self.assertEqual(response["answer"], MODEL_ANSWER)

    async def test_missing_next_action_keeps_model_chain(self):
        response, provider = await self._run("vợt Joola", {"query": "joola"})
        self.assertEqual(len(provider.requests), 2)
        self.assertEqual(response["answer"], MODEL_ANSWER)

    async def test_not_found_message_unchanged(self):
        response, provider = await self._run(
            "vợt xyz",
            {"query": "xyz", "next_action": "view"},
            {"found": False, "message": "Mình chưa tìm thấy sản phẩm khớp."},
        )
        self.assertEqual(len(provider.requests), 1)
        self.assertEqual(response["answer"], "Mình chưa tìm thấy sản phẩm khớp.")


class SearchShortcutUtilsTest(unittest.TestCase):
    def test_default_call_keeps_search_chainable(self):
        self.assertIsNone(format_structured_tool_result("search_products", _search_result()))

    def test_opt_in_formats_search(self):
        answer = format_structured_tool_result(
            "search_products", _search_result(), search_is_final=True
        )
        self.assertIn("Mình tìm thấy 2 sản phẩm", answer)

    def test_advisory_detection_with_and_without_accents(self):
        for message in (
            "tư vấn vợt cho người mới",
            "tu van vot cho nguoi moi",
            "So sánh Joola và Selkirk",
            "cho mình mua 2 cây vợt",
            "giày này có size 42 không",
            "phí ship về Đà Nẵng",
        ):
            self.assertTrue(is_advisory_product_question(message), message)

    def test_plain_lookup_is_not_advisory(self):
        for message in ("vợt Joola giá bao nhiêu", "bóng pickleball", "còn hàng không", ""):
            self.assertFalse(is_advisory_product_question(message), message)


if __name__ == "__main__":
    unittest.main()
