import unittest

from src.agent import AgentRunner
from src.memory import ConversationMemory


class ScopeGuardTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.runner = AgentRunner.__new__(AgentRunner)
        self.runner.memory = ConversationMemory()

    async def test_order_lookup_without_login_stops_before_model(self):
        response = await self.runner.chat(
            session_id="order-no-auth",
            user_message="Xem đơn hàng của tôi",
            user_token=None,
            owner_key="anonymous:order-no-auth",
        )

        self.assertIn("đăng nhập", response["answer"].lower())

    async def test_cart_mutation_without_login_does_not_create_pending_action(self):
        response = await self.runner.chat(
            session_id="cart-no-auth",
            user_message="__ACTION__:add_to_cart product_id=p1 quantity=1",
            user_token=None,
            owner_key="anonymous:cart-no-auth",
        )

        self.assertIn("đăng nhập", response["answer"].lower())
        self.assertIsNone(
            self.runner.memory.get_pending_action(
                "cart-no-auth", "anonymous:cart-no-auth"
            )
        )

    async def test_cart_mutation_with_login_requires_confirmation(self):
        response = await self.runner.chat(
            session_id="cart-auth",
            user_message="__ACTION__:add_to_cart product_id=p1 quantity=1",
            user_token="Bearer local-test-token",
            owner_key="test-owner",
        )

        self.assertTrue(response["confirmation"]["required"])
        pending = self.runner.memory.get_pending_action("cart-auth", "test-owner")
        self.assertEqual(pending["tool_name"], "add_to_cart")

    async def test_payment_link_action_requires_confirmation(self):
        response = await self.runner.chat(
            session_id="payment",
            user_message=(
                "__ACTION__:create_zalopay_payment_url "
                "order_id=000000000000000000000000"
            ),
            user_token="Bearer local-test-token",
            owner_key="test-owner",
        )

        self.assertTrue(response["confirmation"]["required"])
        pending = self.runner.memory.get_pending_action("payment", "test-owner")
        self.assertEqual(pending["tool_name"], "create_zalopay_payment_url")

    async def test_internal_order_confirm_cannot_be_called_directly(self):
        response = await self.runner.chat(
            session_id="create-direct",
            user_message=(
                "__ACTION__:create_order_from_preview "
                "confirmation_token=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
            ),
            user_token="Bearer local-test-token",
            owner_key="test-owner",
        )

        self.assertIn("bản xem trước", response["answer"].lower())
        self.assertNotIn("confirmation", response)

    async def test_cancel_and_refund_actions_remain_refused(self):
        for action in ("cancel_my_order", "refund_order"):
            response = await self.runner.chat(
                session_id=f"blocked-{action}",
                user_message=f"__ACTION__:{action} order_id=abc",
                user_token="Bearer local-test-token",
                owner_key="test-owner",
            )
            self.assertIn("không nằm trong phạm vi", response["answer"].lower())


if __name__ == "__main__":
    unittest.main()
