import unittest

from src.memory import ConversationMemory


class ConversationMemoryTest(unittest.TestCase):
    def test_pending_action_roundtrip(self):
        memory = ConversationMemory()
        memory.add_user_turn("s1", "owner1", "hello")
        memory.set_pending_action(
            "s1",
            "owner1",
            {"tool_name": "add_to_cart", "args": {"product_id": "p1"}},
        )

        pending = memory.get_pending_action("s1", "owner1")
        self.assertIsNotNone(pending)
        self.assertEqual(pending["tool_name"], "add_to_cart")

        memory.clear_pending_action("s1", "owner1")
        self.assertIsNone(memory.get_pending_action("s1", "owner1"))

    def test_pending_action_owner_isolated(self):
        memory = ConversationMemory()
        memory.add_user_turn("s1", "owner1", "hello")
        memory.set_pending_action(
            "s1",
            "owner1",
            {"tool_name": "add_to_cart", "args": {"product_id": "p1"}},
        )

        with self.assertRaises(PermissionError):
            memory.get_pending_action("s1", "owner2")


if __name__ == "__main__":
    unittest.main()
