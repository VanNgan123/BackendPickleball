"""Doi so luong trong gio qua chatbot.

Loi da gap: bo nho hoi thoai chi luu chu nen o luot sau model khong con ID that
va tu bia ID tu ten san pham (vd "PJ758A"). The xac nhan van hien ra, khach bam
Xac nhan thi backend tu choi va khach chi thay "chua lay duoc du lieu".
"""
import unittest
from unittest.mock import patch

import httpx

from src.agent import AgentRunner
from src.agent_utils import build_confirmation_payload, resolve_cart_line
from src.llm_provider import LLMResponse, ToolCall
from src.memory import ConversationMemory
from src.tools import cart_tools

KNEE = {
    "product_id": "6ae80bdf101bfd2a9eedd95f",
    "name": "Bó đầu gối PJ 758A chính hãng",
    "price": 165000,
    "quantity": 1,
    "size": "",
}
SHOE_41 = {"product_id": "a" * 24, "name": "Giày Asics Gel", "price": 2000000, "quantity": 1, "size": "41"}
SHOE_42 = {"product_id": "a" * 24, "name": "Giày Asics Gel", "price": 2000000, "quantity": 2, "size": "42"}
BALL = {"product_id": "b" * 24, "name": "Bóng Pickleball Franklin X-40", "price": 50000, "quantity": 3, "size": ""}


def _cart(*lines):
    return {"found": True, "item_count": len(lines), "items": [dict(line) for line in lines], "estimated_total": 0}


class ResolveCartLineTest(unittest.TestCase):
    def test_exact_id(self):
        line, _ = resolve_cart_line([KNEE, BALL], BALL["product_id"])
        self.assertIs(line, BALL)

    def test_invented_id_with_single_line_uses_that_line(self):
        line, _ = resolve_cart_line([KNEE], "PJ758A")
        self.assertEqual(line["product_id"], KNEE["product_id"])

    def test_invented_id_matches_by_name(self):
        line, _ = resolve_cart_line([KNEE, BALL], "PJ758A")
        self.assertIs(line, KNEE)
        line, _ = resolve_cart_line([KNEE, BALL], "bong pickleball franklin")
        self.assertIs(line, BALL)

    def test_unknown_product_asks_instead_of_guessing(self):
        line, candidates = resolve_cart_line([KNEE, BALL], "vot-joola")
        self.assertIsNone(line)
        self.assertEqual(len(candidates), 2)

    def test_unknown_object_id_is_not_name_matched(self):
        line, _ = resolve_cart_line([KNEE, BALL], "c" * 24)
        self.assertIsNone(line)

    def test_same_product_in_two_sizes(self):
        line, _ = resolve_cart_line([SHOE_41, SHOE_42, KNEE], "a" * 24, "42")
        self.assertIs(line, SHOE_42)
        line, candidates = resolve_cart_line([SHOE_41, SHOE_42, KNEE], "a" * 24)
        self.assertIsNone(line)
        self.assertEqual(len(candidates), 2)

    def test_confirmation_names_product_and_quantities(self):
        msg = build_confirmation_payload("update_cart_item", {"quantity": 2}, KNEE)["message"]
        self.assertEqual(msg, "Đổi số lượng Bó đầu gối PJ 758A chính hãng từ 1 thành 2?")
        msg = build_confirmation_payload("update_cart_item", {"quantity": 0}, SHOE_42)["message"]
        self.assertEqual(msg, "Xóa Giày Asics Gel (size 42) khỏi giỏ hàng?")


class SequenceProvider:
    def __init__(self, responses):
        self.responses = list(responses)

    async def generate(self, **kwargs):
        return self.responses.pop(0)


class CartUpdateLoopTest(unittest.IsolatedAsyncioTestCase):
    def _runner(self, cart, model_args):
        runner = AgentRunner.__new__(AgentRunner)
        runner.memory = ConversationMemory()
        runner._provider = SequenceProvider(
            [
                LLMResponse(
                    tool_calls=[ToolCall(name="update_cart_item", args=model_args, call_id="u1")],
                    assistant_message={"role": "assistant", "content": ""},
                )
            ]
        )
        runner.executed = []

        async def execute(name, args, token):
            runner.executed.append((name, dict(args)))
            if name == "get_my_cart":
                return cart
            if name == "update_cart_item":
                return {"success": True, "message": f"Đã cập nhật số lượng thành {args['quantity']}."}
            raise AssertionError("tool khong mong doi: " + name)

        runner._execute_tool = execute
        return runner

    async def _ask(self, runner, message):
        return await runner.chat(
            session_id="cart", owner_key="owner-cart", user_message=message, user_token="Bearer t"
        )

    async def test_invented_id_is_replaced_by_real_cart_line(self):
        runner = self._runner(_cart(KNEE), {"product_id": "PJ758A", "quantity": 2})
        response = await self._ask(runner, "đổi số lượng cho tôi thành 2")

        self.assertEqual(response["answer"], "Đổi số lượng Bó đầu gối PJ 758A chính hãng từ 1 thành 2?")
        pending = runner.memory.get_pending_action("cart", "owner-cart")
        self.assertEqual(pending["args"], {"product_id": KNEE["product_id"], "quantity": 2})
        # Chua thuc thi thay doi nao truoc khi khach xac nhan
        self.assertEqual([name for name, _ in runner.executed], ["get_my_cart"])

        confirmed = await self._ask(runner, "xác nhận")
        self.assertEqual(
            runner.executed[-1], ("update_cart_item", {"product_id": KNEE["product_id"], "quantity": 2})
        )
        self.assertNotIn("chưa lấy được dữ liệu", confirmed["answer"])

    async def test_size_of_matched_line_is_kept(self):
        runner = self._runner(_cart(SHOE_41, SHOE_42), {"product_id": "a" * 24, "quantity": 3, "size": "41"})
        await self._ask(runner, "đổi giày size 41 thành 3 đôi")
        pending = runner.memory.get_pending_action("cart", "owner-cart")
        self.assertEqual(pending["args"], {"product_id": "a" * 24, "quantity": 3, "size": "41"})

    async def test_ambiguous_request_asks_which_product(self):
        runner = self._runner(_cart(KNEE, BALL), {"product_id": "vot-joola", "quantity": 2})
        response = await self._ask(runner, "đổi số lượng thành 2")

        self.assertIn("Mình chưa xác định được sản phẩm", response["answer"])
        self.assertIn("Bó đầu gối PJ 758A chính hãng × 1", response["answer"])
        self.assertIsNone(runner.memory.get_pending_action("cart", "owner-cart"))
        self.assertIsNone(response.get("confirmation"))

    async def test_same_quantity_needs_no_confirmation(self):
        runner = self._runner(_cart(KNEE), {"product_id": "PJ758A", "quantity": 1})
        response = await self._ask(runner, "để số lượng là 1")
        self.assertIn("đã có số lượng 1", response["answer"])
        self.assertIsNone(runner.memory.get_pending_action("cart", "owner-cart"))

    async def test_empty_cart(self):
        runner = self._runner({"found": False, "message": "Giỏ hàng của bạn đang trống."},
                              {"product_id": "x", "quantity": 2})
        response = await self._ask(runner, "đổi số lượng thành 2")
        self.assertEqual(response["answer"], "Giỏ hàng của bạn đang trống.")
        self.assertIsNone(runner.memory.get_pending_action("cart", "owner-cart"))


class CartReadThenUpdateTest(unittest.IsolatedAsyncioTestCase):
    """Model co the goi get_my_cart truoc de lay ID that roi moi goi update_cart_item.
    Truoc day cau liet ke gio dung san tra loi ngay, khach hoi doi so luong lai nhan
    ve danh sach gio va khong co gi thay doi."""

    def _runner(self, responses):
        runner = AgentRunner.__new__(AgentRunner)
        runner.memory = ConversationMemory()
        runner._provider = SequenceProvider(responses)
        runner.provider_calls = runner._provider.responses

        async def execute(name, args, token):
            if name == "get_my_cart":
                return _cart(KNEE)
            raise AssertionError("tool khong mong doi: " + name)

        runner._execute_tool = execute
        return runner

    @staticmethod
    def _call(name, args):
        return LLMResponse(
            tool_calls=[ToolCall(name=name, args=args, call_id=name)],
            assistant_message={"role": "assistant", "content": ""},
        )

    async def test_change_request_continues_after_reading_cart(self):
        runner = self._runner([
            self._call("get_my_cart", {}),
            self._call("update_cart_item", {"product_id": KNEE["product_id"], "quantity": 2}),
        ])
        response = await runner.chat(
            session_id="c2", owner_key="o2", user_message="đổi số lượng cho tôi thành 2", user_token="Bearer t"
        )
        self.assertEqual(response["answer"], "Đổi số lượng Bó đầu gối PJ 758A chính hãng từ 1 thành 2?")
        self.assertEqual(runner.provider_calls, [])
        self.assertEqual(runner.memory.get_pending_action("c2", "o2")["args"]["quantity"], 2)

    async def test_plain_cart_view_still_answers_without_second_model_call(self):
        runner = self._runner([self._call("get_my_cart", {}), LLMResponse(text="KHONG_DUOC_GOI")])
        response = await runner.chat(
            session_id="c3", owner_key="o3", user_message="giỏ hàng của tôi", user_token="Bearer t"
        )
        self.assertIn("Giỏ hàng của bạn có 1 sản phẩm", response["answer"])
        self.assertEqual(len(runner.provider_calls), 1)


class CartChangeIntentTest(unittest.TestCase):
    def test_detects_change_and_remove(self):
        from src.agent_utils import is_cart_change_request
        for message in (
            "đổi số lượng cho tôi thành 2",
            "đổi bó đầu gối thành 3 cái",
            "tăng lên 2 cái",
            "sua so luong",
            "xóa bóng khỏi giỏ",
            "bỏ cái bó gối trong giỏ đi",
        ):
            self.assertTrue(is_cart_change_request(message), message)
        for message in ("giỏ hàng của tôi", "xem giỏ hàng", "chính sách đổi trả", "bỏ qua", ""):
            self.assertFalse(is_cart_change_request(message), message)


class _Resp:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            req = httpx.Request("PUT", "http://test")
            raise httpx.HTTPStatusError("err", request=req, response=httpx.Response(self.status_code, request=req))


class _Client:
    def __init__(self, response):
        self.response = response

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def put(self, url, **kwargs):
        return self.response


class UpdateCartBackendMessageTest(unittest.IsolatedAsyncioTestCase):
    async def _update(self, response):
        with patch.object(cart_tools.httpx, "AsyncClient", return_value=_Client(response)):
            return await cart_tools.execute_update_cart_item(
                product_id="6ae80bdf101bfd2a9eedd95f", quantity=2, user_token="Bearer t"
            )

    async def test_business_message_is_shown_not_masked(self):
        result = await self._update(_Resp(400, {"status": "ERR", "message": "Sản phẩm không tồn tại trong giỏ."}))
        self.assertEqual(result, {"error": "Sản phẩm không tồn tại trong giỏ."})

    async def test_non_json_400_uses_safe_fallback(self):
        result = await self._update(_Resp(400, ValueError("not json")))
        self.assertEqual(result, {"error": "Không thể cập nhật giỏ hàng."})

    async def test_server_error_still_reported_as_technical(self):
        result = await self._update(_Resp(500, {"message": "boom"}))
        self.assertIn("Lỗi API (500)", result["error"])


if __name__ == "__main__":
    unittest.main()
