import json
import unittest

from src.main import _sse


class StreamEventTest(unittest.TestCase):
    def test_sse_serializes_unicode_event(self):
        encoded = _sse({"type": "token", "text": "Xin chào"})

        self.assertTrue(encoded.startswith("event: token\n"))
        data_line = next(line for line in encoded.splitlines() if line.startswith("data: "))
        payload = json.loads(data_line.removeprefix("data: "))
        self.assertEqual(payload["text"], "Xin chào")


if __name__ == "__main__":
    unittest.main()
