import asyncio
import unittest
from unittest.mock import AsyncMock

from src.agent import AgentRunner
from src.llm_provider import LLMResponse, ToolCall
from src.memory import ConversationMemory


class SequenceProvider:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    async def generate(self, **kwargs):
        self.requests.append(kwargs)
        return self.responses.pop(0)


class AgentProviderLoopTest(unittest.IsolatedAsyncioTestCase):
    async def test_confirmed_cart_action_requests_structured_checkout_form(self):
        runner = AgentRunner.__new__(AgentRunner)
        runner.memory = ConversationMemory()
        runner._execute_tool = AsyncMock(return_value={"success": True})
        runner.memory.set_pending_action(
            "checkout-form",
            "owner-checkout",
            {
                "tool_name": "add_to_cart",
                "args": {"product_id": "p1", "quantity": 2},
            },
        )

        response = await runner.chat(
            session_id="checkout-form",
            owner_key="owner-checkout",
            user_message="xác nhận",
            user_token="Bearer test-token",
        )

        form = response["metadata"]["checkout_form"]
        self.assertEqual(form["product_id"], "p1")
        self.assertEqual(form["quantity"], 2)
        # Danh sach "Mua ngay" cua cuoc chat chi gom san pham vua them
        self.assertEqual(
            [(i["product_id"], i["quantity"]) for i in form["items"]], [("p1", 2)]
        )

    async def test_checkout_form_creates_preview_and_final_confirmation(self):
        runner = AgentRunner.__new__(AgentRunner)
        runner.memory = ConversationMemory()
        runner._execute_tool = AsyncMock(
            side_effect=[
                {"success": True},
                {
                    "confirmation_token": "a" * 64,
                    "items": [{"name": "Vợt A", "quantity": 2}],
                    "subtotal": 1000000,
                    "discount_amount": 0,
                    "shipping_fee": 30000,
                    "total": 1030000,
                    "payment_method": "COD",
                    "shipping_address": {
                        "fullName": "Nguyen Van A",
                        "phone": "0387023315",
                        "address": "17 Hoang Thuc Tram",
                        "ward": "Hoa Cuong",
                        "district": "Hai Chau",
                        "city": "Da Nang",
                    },
                },
            ]
        )

        response = await runner.preview_checkout_form(
            session_id="preview-form",
            memory_owner="owner-preview",
            user_token="Bearer test-token",
            shipping_address={
                "fullName": "Nguyen Van A",
                "phone": "0387023315",
                "address": "17 Hoang Thuc Tram",
                "ward": "Hoa Cuong",
                "district": "Hai Chau",
                "city": "Da Nang",
            },
            payment_method="COD",
            product_id="p1",
            quantity=2,
        )

        self.assertEqual(response["confirmation"]["tool_name"], "create_order_from_preview")
        pending = runner.memory.get_pending_action("preview-form", "owner-preview")
        self.assertEqual(pending["tool_name"], "create_order_from_preview")
        self.assertEqual(runner._execute_tool.await_count, 2)

    async def test_product_search_can_continue_to_cart_confirmation(self):
        search_call = ToolCall(
            name="search_products",
            args={
                "query": "vợt control",
                "next_action": "add_to_cart",
                "requested_quantity": "1 cây",
            },
            call_id="call-1",
        )
        provider = SequenceProvider(
            [
                LLMResponse(
                    tool_calls=[search_call],
                    assistant_message={"role": "assistant", "content": ""},
                ),
            ]
        )
        runner = AgentRunner.__new__(AgentRunner)
        runner.memory = ConversationMemory()
        runner._provider = provider
        runner._execute_tool = AsyncMock(
            return_value={"products": [{"_id": "p1", "name": "Vợt A"}]}
        )

        response = await runner.chat(
            session_id="s1",
            owner_key="owner-s1",
            user_message="Mua một cây vợt control",
            user_token="Bearer test-token",
        )

        self.assertTrue(response["confirmation"]["required"])
        self.assertEqual(len(provider.requests), 1)
        runner._execute_tool.assert_awaited_once()
        pending = runner.memory.get_pending_action("s1", "owner-s1")
        self.assertEqual(pending["tool_name"], "add_to_cart")

    async def test_sensitive_model_tool_call_stops_for_confirmation(self):
        call = ToolCall(
            name="add_to_cart",
            args={"product_id": "p1", "quantity": 1},
            call_id="call-2",
        )
        provider = SequenceProvider(
            [
                LLMResponse(
                    tool_calls=[call],
                    assistant_message={"role": "assistant", "content": ""},
                )
            ]
        )
        runner = AgentRunner.__new__(AgentRunner)
        runner.memory = ConversationMemory()
        runner._provider = provider
        runner._execute_tool = AsyncMock()

        response = await runner.chat(
            session_id="s2",
            owner_key="owner-2",
            user_message="Thêm sản phẩm p1 vào giỏ",
            user_token="Bearer test-token",
        )

        self.assertTrue(response["confirmation"]["required"])
        # Chi duoc goi tool chi doc (lay danh sach size), khong duoc thuc thi add_to_cart
        executed = [c.args[0] for c in runner._execute_tool.await_args_list]
        self.assertNotIn("add_to_cart", executed)
        self.assertTrue(set(executed) <= {"get_product_detail"})
        pending = runner.memory.get_pending_action("s2", "owner-2")
        self.assertEqual(pending["tool_name"], "add_to_cart")

    async def test_multiple_read_tools_execute_concurrently(self):
        calls = [
            ToolCall(name="search_products", args={"query": "vợt"}, call_id="p1"),
            ToolCall(name="get_product_reviews", args={"product_id": "p1"}, call_id="r1"),
        ]
        provider = SequenceProvider(
            [
                LLMResponse(
                    tool_calls=calls,
                    assistant_message={"role": "assistant", "content": ""},
                ),
                LLMResponse(text="Mình đã tổng hợp sản phẩm và đánh giá."),
            ]
        )
        runner = AgentRunner.__new__(AgentRunner)
        runner.memory = ConversationMemory()
        runner._provider = provider
        active = 0
        peak = 0

        async def execute(name, args, token):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.02)
            active -= 1
            if name == "search_products":
                return {"products": [{"_id": "p1", "name": "Vợt A"}], "count": 1}
            return {"average_rating": 4.8, "total_reviews": 10}

        runner._execute_tool = execute
        response = await runner.chat(
            session_id="parallel",
            owner_key="anonymous:parallel",
            user_message="Tìm vợt và đánh giá",
        )

        self.assertEqual(peak, 2)
        self.assertEqual(response["answer"], "Mình đã tổng hợp sản phẩm và đánh giá.")
        self.assertEqual(response["products"][0]["name"], "Vợt A")


if __name__ == "__main__":
    unittest.main()
