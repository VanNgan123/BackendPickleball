"""Chon size ngay tren the xac nhan add_to_cart (khong goi cloud, khong goi backend that)."""

import unittest
from unittest.mock import AsyncMock

from src.agent import AgentRunner
from src.agent_utils import parse_size_choice
from src.memory import ConversationMemory

SIZES = ["39", "40", "41", "42"]


def make_runner(sizes):
    runner = AgentRunner.__new__(AgentRunner)
    runner.memory = ConversationMemory()

    async def fake_execute(name, args, token):
        if name == "get_product_detail":
            return {"product_id": args["product_id"], "name": "Giày Test", "sizes": sizes}
        if name == "add_to_cart":
            return {"success": True}
        return {}

    runner._execute_tool = AsyncMock(side_effect=fake_execute)
    return runner


class ParseSizeChoiceTests(unittest.TestCase):
    def test_accepts_plain_and_prefixed_size(self):
        self.assertEqual(parse_size_choice("41", SIZES), "41")
        self.assertEqual(parse_size_choice("size 41", SIZES), "41")
        self.assertEqual(parse_size_choice("xác nhận size 41", SIZES), "41")
        self.assertEqual(parse_size_choice("m", ["S", "M", "L"]), "M")

    def test_rejects_ambiguous_or_unknown(self):
        self.assertIsNone(parse_size_choice("xác nhận", SIZES))
        self.assertIsNone(parse_size_choice("size 47", SIZES))
        self.assertIsNone(parse_size_choice("41 hay 42", SIZES))
        self.assertIsNone(parse_size_choice("giày nào bền hơn 41", SIZES))


class SizeConfirmationFlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_card_offers_sizes_and_confirm_without_size_is_blocked(self):
        runner = make_runner(SIZES)
        response = await runner.chat(
            session_id="s1", owner_key="o1", user_token="Bearer t",
            user_message="__ACTION__:add_to_cart product_id=p1 quantity=1",
        )
        self.assertEqual(response["confirmation"]["size_options"], SIZES)

        blocked = await runner.chat(
            session_id="s1", owner_key="o1", user_token="Bearer t", user_message="xác nhận",
        )
        self.assertIn("chọn size", blocked["answer"])
        executed = [c.args[0] for c in runner._execute_tool.await_args_list]
        self.assertNotIn("add_to_cart", executed)
        self.assertIsNotNone(runner.memory.get_pending_action("s1", "o1"))

    async def test_choosing_size_executes_with_that_size(self):
        runner = make_runner(SIZES)
        await runner.chat(
            session_id="s2", owner_key="o2", user_token="Bearer t",
            user_message="__ACTION__:add_to_cart product_id=p1 quantity=1",
        )
        done = await runner.chat(
            session_id="s2", owner_key="o2", user_token="Bearer t",
            user_message="xác nhận size 41",
        )
        self.assertIn("thành công", done["answer"])
        runner._execute_tool.assert_any_await(
            "add_to_cart", {"product_id": "p1", "quantity": 1, "size": "41"}, "Bearer t"
        )
        self.assertIsNone(runner.memory.get_pending_action("s2", "o2"))

    async def test_product_without_sizes_keeps_old_flow(self):
        runner = make_runner([])
        response = await runner.chat(
            session_id="s3", owner_key="o3", user_token="Bearer t",
            user_message="__ACTION__:add_to_cart product_id=p2 quantity=1",
        )
        self.assertNotIn("size_options", response["confirmation"])
        done = await runner.chat(
            session_id="s3", owner_key="o3", user_token="Bearer t", user_message="xác nhận",
        )
        self.assertIn("thành công", done["answer"])


if __name__ == "__main__":
    unittest.main()


class ChatBasketTests(unittest.IsolatedAsyncioTestCase):
    """Mua 2 san pham khac nhau trong chat: don chi gom 2 mon do, khong lay mon cu trong gio."""

    async def test_two_products_added_in_chat_are_previewed_together(self):
        calls = []

        async def fake_execute(name, args, token):
            calls.append((name, args))
            if name == "get_product_detail":
                sizes = ["40", "41"] if args["product_id"] == "shoe" else []
                return {"product_id": args["product_id"], "name": args["product_id"], "sizes": sizes}
            if name == "add_to_cart":
                return {"success": True}
            if name == "preview_order_from_cart":
                return {"confirmation_token": "t" * 64, "scope": "selected", "items": []}
            return {}

        runner = AgentRunner.__new__(AgentRunner)
        runner.memory = ConversationMemory()
        runner._execute_tool = AsyncMock(side_effect=fake_execute)

        for msg in ("__ACTION__:add_to_cart product_id=paddle quantity=1", "xác nhận",
                    "__ACTION__:add_to_cart product_id=shoe quantity=1", "size 41"):
            last = await runner.chat(session_id="b1", owner_key="o", user_token="Bearer t", user_message=msg)

        items = last["metadata"]["checkout_form"]["items"]
        self.assertEqual([(i["product_id"], i["size"]) for i in items], [("paddle", ""), ("shoe", "41")])

        await runner.preview_checkout_form(
            session_id="b1", memory_owner="o", user_token="Bearer t",
            shipping_address={"fullName": "A", "phone": "0912345678", "address": "x"},
            payment_method="COD", product_id="shoe", quantity=3, size="41",
        )
        preview_args = next(args for name, args in calls if name == "preview_order_from_cart")
        self.assertEqual(
            preview_args["items"],
            [{"product_id": "paddle", "size": ""}, {"product_id": "shoe", "size": "41"}],
        )
        # Don co 2 san pham nen khong sua so luong theo bieu mau
        self.assertNotIn("update_cart_item", [name for name, _ in calls])


class CheckoutIntentTests(unittest.IsolatedAsyncioTestCase):
    def test_detects_checkout_but_not_questions(self):
        from src.agent_utils import is_checkout_request

        for text in ("oke mua ngay", "Đặt hàng", "Cho tôi bảng để nhập thông tin", "chốt đơn"):
            self.assertTrue(is_checkout_request(text), text)
        for text in ("Làm sao để đặt hàng?", "Có những phương thức thanh toán nào",
                     "đơn hàng của tôi", "vợt nào nhẹ"):
            self.assertFalse(is_checkout_request(text), text)

    async def test_mua_ngay_returns_form_with_whole_cart_when_nothing_chosen_in_chat(self):
        async def fake_execute(name, args, token):
            if name == "get_my_cart":
                return {"found": True, "items": [
                    {"product_id": "paddle", "name": "Vợt", "quantity": 2, "size": ""},
                    {"product_id": "shoe", "name": "Giày", "quantity": 1, "size": "40"},
                ]}
            return {}

        runner = AgentRunner.__new__(AgentRunner)
        runner.memory = ConversationMemory()
        runner._execute_tool = AsyncMock(side_effect=fake_execute)
        response = await runner.chat(
            session_id="c1", owner_key="o", user_token="Bearer t", user_message="oke mua ngay"
        )
        form = response["metadata"]["checkout_form"]
        self.assertEqual(form["scope"], "cart")
        self.assertEqual(form["product_id"], "")  # dat ca gio
        self.assertEqual(len(form["items"]), 2)
        self.assertIn("size 40", response["answer"])

    async def test_mua_ngay_requires_login(self):
        runner = AgentRunner.__new__(AgentRunner)
        runner.memory = ConversationMemory()
        runner._execute_tool = AsyncMock()
        response = await runner.chat(session_id="c2", owner_key="o", user_message="đặt hàng")
        self.assertIn("đăng nhập", response["answer"])
        self.assertNotIn("metadata", response)
