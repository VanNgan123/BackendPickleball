import unittest
import importlib.util
from pathlib import Path
from unittest.mock import patch

import httpx

from src.agent_utils import (
    DISABLED_AGENT_TOOLS,
    SENSITIVE_TOOLS,
    build_confirmation_payload,
    slim_tool_result_for_model,
)


def load_tool_module(filename: str):
    module_path = Path(__file__).resolve().parents[1] / "src" / "tools" / filename
    spec = importlib.util.spec_from_file_location(filename.replace(".py", ""), module_path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


cart_tools = load_tool_module("cart_tools.py")
coupon_tools = load_tool_module("coupon_tools.py")
order_tools = load_tool_module("order_tools.py")
payment_tools = load_tool_module("payment_tools.py")
product_tools = load_tool_module("product_tools.py")
shipping_tools = load_tool_module("shipping_tools.py")


class FailingAsyncClient:
    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def get(self, *args, **kwargs):
        raise httpx.ConnectError("backend unavailable")


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code
        self.text = str(payload)

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            request = httpx.Request("POST", "http://test")
            response = httpx.Response(self.status_code, request=request)
            raise httpx.HTTPStatusError("error", request=request, response=response)


class RecordingAsyncClient:
    def __init__(self, response):
        self.response = response
        self.calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.response


class ToolSafetyTest(unittest.IsolatedAsyncioTestCase):
    async def test_cart_read_requires_auth(self):
        result = await cart_tools.execute_get_my_cart(user_token=None)

        self.assertIn("error", result)
        self.assertTrue(result["error"])

    async def test_order_read_requires_auth(self):
        result = await order_tools.execute_get_my_orders(user_token=None)

        self.assertIn("error", result)
        self.assertTrue(result["error"])

    async def test_coupon_requires_auth(self):
        result = await coupon_tools.execute_validate_coupon(
            code="PICKLE10",
            user_token=None,
        )

        self.assertIn("error", result)
        self.assertTrue(result["error"])

    async def test_mutation_requires_auth_even_after_confirmation(self):
        result = await cart_tools.execute_add_to_cart(
            product_id="abc123",
            quantity=1,
            user_token=None,
        )

        self.assertIn("error", result)
        self.assertTrue(result["error"])

    def test_sensitive_action_confirmation_payload(self):
        payload = build_confirmation_payload(
            "add_to_cart",
            {"product_id": "abc123", "quantity": 1},
        )

        self.assertTrue(payload["required"])
        self.assertEqual(payload["tool_name"], "add_to_cart")
        self.assertTrue(payload["title"])
        self.assertTrue(payload["confirm_label"])
        self.assertTrue(payload["cancel_label"])

    async def test_order_creation_and_payment_link_require_auth(self):
        create_result = await order_tools.execute_create_order_from_preview(
            confirmation_token="a" * 64,
            user_token=None,
        )
        payment_result = await payment_tools.execute_create_zalopay_payment_url(
            order_id="abc",
            user_token=None,
        )

        self.assertIn("error", create_result)
        self.assertIn("error", payment_result)

    def test_dangerous_actions_remain_disabled_for_agent(self):
        disabled = {
            "calculate_discount",
            "create_order",
            "create_order_from_cart",
            "cancel_my_order",
            "cancel_order",
            "refund_order",
            "refund_payment",
            "mark_order_as_paid",
            "create_vnpay_payment_url",
        }

        self.assertTrue(disabled.issubset(DISABLED_AGENT_TOOLS))
        self.assertTrue(disabled.isdisjoint(SENSITIVE_TOOLS))

    def test_disabled_actions_are_not_registered_as_agent_tools(self):
        tools_dir = Path(__file__).resolve().parents[1] / "src" / "tools"
        registry = (tools_dir / "__init__.py").read_text(encoding="utf-8")

        self.assertNotIn('"create_order":', registry)
        self.assertNotIn('"create_order_from_cart":', registry)
        self.assertNotIn('"cancel_my_order":', registry)
        self.assertNotIn('"refund_order":', registry)
        self.assertNotIn('"refund_payment":', registry)
        self.assertNotIn('"mark_order_as_paid":', registry)
        self.assertNotIn('"create_vnpay_payment_url":', registry)
        self.assertNotIn('"calculate_discount":', registry)
        self.assertIn('"create_zalopay_payment_url":', registry)
        self.assertIn('"validate_coupon":', registry)
        self.assertIn('"estimate_shipping_fee":', registry)
        self.assertTrue((tools_dir / "payment_tools.py").exists())

    async def test_product_search_api_failure_returns_error_not_fake_data(self):
        with patch.object(product_tools.httpx, "AsyncClient", FailingAsyncClient):
            result = await product_tools.execute_search_products(query="Kamito")

        self.assertIn("error", result)
        self.assertNotIn("products", result)

    def test_coupon_and_shipping_declarations_do_not_accept_client_totals(self):
        coupon_parameters = coupon_tools.COUPON_TOOL_DECLARATION["parameters"]
        shipping_parameters = shipping_tools.SHIPPING_TOOL_DECLARATION["parameters"]
        self.assertEqual(set(coupon_parameters["properties"]), {"code"})
        self.assertEqual(shipping_parameters["properties"], {})

    async def test_coupon_tool_calls_safe_cart_quote_endpoint(self):
        client = RecordingAsyncClient(
            FakeResponse(
                {
                    "data": {
                        "subtotal": 1000000,
                        "discount_amount": 100000,
                        "shipping_fee": 30000,
                        "total": 930000,
                        "coupon": {"code": "SAFE10"},
                    }
                }
            )
        )
        with patch.object(coupon_tools.httpx, "AsyncClient", return_value=client):
            result = await coupon_tools.execute_validate_coupon(
                code="SAFE10",
                user_token="Bearer token",
            )

        url, kwargs = client.calls[0]
        self.assertTrue(url.endswith("/api/orders/agent/quote"))
        self.assertEqual(kwargs["json"], {"couponCode": "SAFE10"})
        self.assertEqual(result["total"], 930000)

    async def test_order_preview_and_confirm_use_dedicated_endpoints(self):
        preview_client = RecordingAsyncClient(
            FakeResponse({"data": {"confirmation_token": "a" * 64}})
        )
        with patch.object(order_tools.httpx, "AsyncClient", return_value=preview_client):
            preview = await order_tools.execute_preview_order_from_cart(
                shipping_address={
                    "fullName": "A",
                    "phone": "0912345678",
                    "address": "Test",
                },
                payment_method="COD",
                user_token="Bearer token",
            )

        self.assertEqual(preview["confirmation_token"], "a" * 64)
        self.assertTrue(preview_client.calls[0][0].endswith("/api/orders/agent/preview"))

        confirm_client = RecordingAsyncClient(
            FakeResponse(
                {
                    "data": {
                        "_id": "order-1",
                        "status": "Pending",
                        "paymentStatus": "Unpaid",
                        "paymentMethod": "COD",
                    },
                    "replayed": False,
                },
                status_code=201,
            )
        )
        with patch.object(order_tools.httpx, "AsyncClient", return_value=confirm_client):
            result = await order_tools.execute_create_order_from_preview(
                confirmation_token="a" * 64,
                user_token="Bearer token",
            )

        self.assertEqual(result["order_id"], "order-1")
        self.assertEqual(
            confirm_client.calls[0][1]["json"],
            {"confirmationToken": "a" * 64},
        )

    async def test_payment_tool_only_returns_gateway_link(self):
        client = RecordingAsyncClient(
            FakeResponse({"status": "OK", "paymentUrl": "https://zalopay.vn/pay"})
        )
        with patch.object(payment_tools.httpx, "AsyncClient", return_value=client):
            result = await payment_tools.execute_create_zalopay_payment_url(
                order_id="order-1",
                user_token="Bearer token",
            )

        self.assertEqual(result["payment_url"], "https://zalopay.vn/pay")
        self.assertEqual(client.calls[0][1]["json"], {"orderId": "order-1"})

    def test_provider_neutral_tool_results_hide_preview_token(self):
        agent_source = (
            Path(__file__).resolve().parents[1] / "src" / "agent.py"
        ).read_text(encoding="utf-8")

        self.assertIn("tool_result_message(call, model_tool_result)", agent_source)
        self.assertNotIn("from google", agent_source)

        # Token xác nhận phải bị loại khỏi payload trước khi nạp vào model.
        slimmed = slim_tool_result_for_model(
            "preview_order_from_cart",
            {"confirmation_token": "secret-token", "total": 1_040_000},
        )
        self.assertNotIn("confirmation_token", slimmed)
        self.assertEqual(slimmed["total"], 1_040_000)


if __name__ == "__main__":
    unittest.main()
