"""Provider-neutral tool-calling agent for the Pickleball chatbot."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from src.agent_utils import (
    DISABLED_AGENT_TOOLS,
    SENSITIVE_TOOLS,
    build_confirmation_payload,
    contains_order_lookup_request,
    contains_user_lookup_request,
    extract_product_cards,
    format_knowledge_context,
    friendly_tool_error,
    cart_line_choice_message,
    format_structured_tool_result,
    is_advisory_product_question,
    is_cart_change_request,
    resolve_cart_line,
    is_confirmation_message,
    is_knowledge_question,
    is_checkout_request,
    is_rejection_message,
    normalize_size_options,
    parse_direct_action,
    parse_size_choice,
    slim_tool_result_for_model,
)
from src.config import MAX_OUTPUT_TOKENS, MAX_TOOL_ITERATIONS
from src.llm_provider import (
    LLMProviderError,
    LLMResponse,
    ToolCall,
    create_chat_provider,
    tool_result_message,
)
from src.memory import ConversationMemory
from src.scope import SYSTEM_PROMPT
from src.tools import ALL_TOOL_DECLARATIONS, TOOL_EXECUTOR_MAP, tool_declarations_for

logger = logging.getLogger(__name__)
EventCallback = Callable[[dict[str, Any]], Awaitable[None]]


class AgentRunner:
    """Runs one safe tool-calling loop using the configured chat provider."""

    def __init__(self, memory: ConversationMemory) -> None:
        self.memory = memory
        self._provider = create_chat_provider()

    async def warm_up(self) -> None:
        await self._provider.warm_up()

    def _timeout_fallback(
        self, *, session_id: str, memory_owner: str, user_message: str
    ) -> dict[str, Any]:
        fallback = (
            "Trợ lý local đang xử lý chậm hơn dự kiến. Bạn hãy thử lại sau vài giây "
            "hoặc hỏi ngắn gọn hơn."
        )
        self.memory.add_user_turn(session_id, memory_owner, user_message)
        self.memory.add_model_turn(session_id, memory_owner, fallback)
        return self._build_response(answer=fallback, session_id=session_id)

    def _provider_error_fallback(
        self,
        *,
        session_id: str,
        memory_owner: str,
        user_message: str,
        error: LLMProviderError,
    ) -> dict[str, Any]:
        if error.code == "quota":
            answer = "Gemini đang hết quota tạm thời. Bạn hãy thử lại sau hoặc chuyển LLM_PROVIDER=ollama."
        else:
            answer = str(error)
        self.memory.add_user_turn(session_id, memory_owner, user_message)
        self.memory.add_model_turn(session_id, memory_owner, answer)
        return self._build_response(answer=answer, session_id=session_id)

    def _build_messages(
        self, history: list[dict[str, Any]], user_message: str
    ) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT}
        ]
        for turn in history:
            role = "assistant" if turn.get("role") == "model" else "user"
            text = "".join(
                str(part.get("text") or "")
                for part in turn.get("parts", [])
                if isinstance(part, dict)
            )
            if text:
                messages.append({"role": role, "content": text})
        messages.append({"role": "user", "content": user_message})
        return messages

    async def _generate(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        on_text: Callable[[str], Awaitable[None]] | None = None,
    ) -> LLMResponse:
        return await self._provider.generate(
            messages=messages,
            tools=ALL_TOOL_DECLARATIONS if tools is None else tools,
            temperature=0.3,
            max_output_tokens=MAX_OUTPUT_TOKENS,
            on_text=on_text,
        )

    @staticmethod
    async def _emit(
        callback: EventCallback | None,
        event: dict[str, Any],
    ) -> None:
        if callback is not None:
            await callback(event)

    async def _execute_tool(
        self,
        function_name: str,
        function_args: dict[str, Any],
        user_token: str | None,
    ) -> Any:
        if function_name in DISABLED_AGENT_TOOLS:
            return {"error": "Thao tác này bị tắt trong AI Agent."}
        executor = TOOL_EXECUTOR_MAP.get(function_name)
        if not executor:
            return {"error": f"Tool '{function_name}' không tồn tại hoặc không được phép."}
        try:
            return await executor(user_token=user_token, **function_args)
        except TypeError:
            logger.warning("Invalid arguments for tool %s", function_name, exc_info=True)
            return {"error": f"Tham số của tool '{function_name}' không hợp lệ."}

    def _format_tool_error(self, tool_result: dict[str, Any]) -> str | None:
        if isinstance(tool_result, dict) and tool_result.get("error"):
            raw = str(tool_result["error"])
            logger.warning("Tool error: %s", raw)
            return friendly_tool_error(raw)
        return None

    @staticmethod
    def _positive_quantity(value: Any) -> int:
        try:
            return max(int(value), 1)
        except (TypeError, ValueError):
            return 1

    def _build_response(
        self,
        *,
        answer: str,
        session_id: str,
        products: list[dict[str, Any]] | None = None,
        confirmation: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        response: dict[str, Any] = {
            "answer": answer,
            "session_id": session_id,
            "products": products or [],
        }
        if confirmation:
            response["confirmation"] = confirmation
        if metadata:
            response["metadata"] = metadata
        return response

    def _extract_metadata(
        self, tool_results: list[tuple[str, dict[str, Any]]]
    ) -> dict[str, Any]:
        metadata: dict[str, Any] = {}
        order_ids: list[str] = []
        for _, tool_result in tool_results:
            if not isinstance(tool_result, dict):
                continue
            if tool_result.get("order_id"):
                order_ids.append(str(tool_result["order_id"]))
            # get_my_orders tra ve danh sach, khong co order_id o cap ngoai cung
            for order in tool_result.get("orders") or []:
                if isinstance(order, dict) and order.get("order_id"):
                    order_ids.append(str(order["order_id"]))
            if tool_result.get("payment_url"):
                metadata["payment_url"] = tool_result["payment_url"]
        if order_ids:
            metadata["order_ids"] = list(dict.fromkeys(order_ids))
        return metadata

    def _remember_response(
        self,
        *,
        session_id: str,
        memory_owner: str,
        user_message: str,
        answer: str,
    ) -> None:
        self.memory.add_user_turn(session_id, memory_owner, user_message)
        self.memory.add_model_turn(session_id, memory_owner, answer)

    async def _build_pending_confirmation(
        self,
        tool_name: str,
        args: dict[str, Any],
        context: dict[str, Any] | None,
        user_token: str | None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Tao pending_action va the xac nhan.

        Voi add_to_cart: neu san pham co size ma khach chua chon size hop le thi dua
        danh sach size vao the xac nhan (size_options) de khach chon ngay tren the,
        thay vi bam Xac nhan xong moi bi backend tu choi vi thieu size.
        """
        pending: dict[str, Any] = {"tool_name": tool_name, "args": args}
        if tool_name != "add_to_cart":
            return pending, build_confirmation_payload(tool_name, args, context)

        product_id = str(args.get("product_id") or "")
        product = (
            context
            if isinstance(context, dict)
            and str(context.get("product_id") or "") == product_id
            and "sizes" in context
            else None
        )
        if product is None and product_id:
            detail = await self._execute_tool(
                "get_product_detail", {"product_id": product_id}, user_token
            )
            if isinstance(detail, dict) and not detail.get("error"):
                product = detail
        product = product or context

        sizes = normalize_size_options((product or {}).get("sizes"))
        current_size = str(args.get("size") or "").strip()
        need_size = bool(sizes) and current_size not in sizes
        if need_size:
            args.pop("size", None)
            pending["size_options"] = sizes

        confirmation = build_confirmation_payload(tool_name, args, product)
        if need_size:
            confirmation["size_options"] = sizes
            confirmation["message"] += " Vui lòng chọn size bên dưới rồi bấm Xác nhận."
        elif current_size:
            confirmation["message"] = confirmation["message"].replace(
                " × ", f" (size {current_size}) × ", 1
            )
        pending["confirmation"] = confirmation
        pending["product_name"] = str((product or {}).get("name") or "")
        return pending, confirmation

    async def _checkout_form_response(
        self, *, session_id: str, memory_owner: str, user_token: str | None
    ) -> dict[str, Any]:
        """Khach noi "mua ngay"/"đặt hàng": hien ngay bieu mau giao hang (khong qua LLM).

        Uu tien cac san pham da chon trong cuoc chat; neu chua chon gi thi dat ca gio.
        """
        if not user_token:
            return self._build_response(
                answer="Bạn cần đăng nhập để đặt hàng.", session_id=session_id
            )
        lines = self.memory.get_chat_lines(session_id, memory_owner)
        scope = "selected"
        if not lines:
            scope = "cart"
            cart = await self._execute_tool("get_my_cart", {}, user_token)
            error = self._format_tool_error(cart)
            if error:
                return self._build_response(answer=error, session_id=session_id)
            lines = [
                {
                    "product_id": str(item.get("product_id") or ""),
                    "size": str(item.get("size") or ""),
                    "quantity": self._positive_quantity(item.get("quantity")),
                    "name": str(item.get("name") or ""),
                }
                for item in (cart.get("items") or [])
                if isinstance(item, dict) and item.get("product_id")
            ]
        if not lines:
            return self._build_response(
                answer="Giỏ hàng của bạn đang trống. Bạn chọn sản phẩm trước rồi mình lên đơn nhé.",
                session_id=session_id,
            )

        item_lines = [
            f"- {line['name'] or 'Sản phẩm'}"
            + (f" (size {line['size']})" if line.get("size") else "")
            + f" × {line['quantity']}"
            for line in lines
        ]
        answer = "\n".join(
            ["Mời bạn điền thông tin giao hàng bên dưới. Đơn sẽ gồm:", *item_lines]
        )
        single = len(lines) == 1
        return self._build_response(
            answer=answer,
            session_id=session_id,
            metadata={
                "checkout_form": {
                    # Ca gio nhieu mon: khong gui product_id de backend dat ca gio
                    "product_id": lines[0]["product_id"] if single or scope == "selected" else "",
                    "quantity": lines[0]["quantity"],
                    "size": lines[0].get("size", "") if single or scope == "selected" else "",
                    "items": lines,
                    "scope": scope,
                }
            },
        )

    def _chat_selection(self, session_id: str, memory_owner: str) -> list[dict[str, Any]]:
        """Cac dong (san pham + size) khach da them vao gio qua cuoc chat nay."""
        return [
            {"product_id": line["product_id"], "size": line.get("size", "")}
            for line in self.memory.get_chat_lines(session_id, memory_owner)
        ]

    def _scope_preview_args(
        self, name: str, args: dict[str, Any], session_id: str, memory_owner: str
    ) -> dict[str, Any]:
        """Xem truoc don tu chat chi gom cac san pham da chon trong chat (Mua ngay)."""
        if name != "preview_order_from_cart":
            return args
        selection = self._chat_selection(session_id, memory_owner)
        return {**args, "items": selection} if selection else args

    async def _handle_confirmed_pending_action(
        self,
        *,
        session_id: str,
        memory_owner: str,
        user_token: str | None,
        pending_action: dict[str, Any],
    ) -> dict[str, Any]:
        tool_name = pending_action["tool_name"]
        tool_args = pending_action.get("args", {})
        result = await self._execute_tool(tool_name, tool_args, user_token)
        self.memory.clear_pending_action(session_id, memory_owner)

        products = extract_product_cards(tool_name, result)
        error = self._format_tool_error(result)
        if not error and tool_name == "add_to_cart":
            self.memory.add_chat_line(
                session_id,
                memory_owner,
                {
                    "product_id": str(tool_args.get("product_id") or ""),
                    "size": str(tool_args.get("size") or ""),
                    "quantity": self._positive_quantity(tool_args.get("quantity")),
                    "name": pending_action.get("product_name") or "",
                },
            )
        elif not error and tool_name == "update_cart_item":
            self.memory.set_chat_line_quantity(
                session_id,
                memory_owner,
                str(tool_args.get("product_id") or ""),
                self._positive_quantity(tool_args.get("quantity")),
                str(tool_args.get("size") or ""),
            )
        elif not error and tool_name == "create_order_from_preview":
            self.memory.clear_chat_lines(session_id, memory_owner)
        if error:
            answer = error
        elif tool_name in {"add_to_cart", "update_cart_item"}:
            answer = "Đã cập nhật giỏ hàng thành công."
        elif tool_name == "create_order_from_preview":
            order_id = result.get("order_id", "")
            answer = f"Đã tạo đơn hàng #{order_id} thành công."
            if result.get("payment_method") == "ZaloPay":
                answer += " Nếu bạn muốn, mình có thể tạo link ZaloPay ở bước xác nhận riêng."
        elif tool_name == "create_zalopay_payment_url":
            answer = (
                "Đã tạo link ZaloPay. Bạn hãy dùng nút bên dưới để tự thanh toán; "
                "Agent chưa thanh toán và không thể trừ tiền thay bạn."
            )
        else:
            answer = "Đã thực hiện thao tác thành công."

        metadata = self._extract_metadata([(tool_name, result)])
        if not error and tool_name in {
            "add_to_cart", "update_cart_item", "create_order_from_preview"
        }:
            # Bao giao dien tai lai gio hang (badge, trang Gio hang) sau khi Agent thay doi
            metadata["cart_changed"] = True
        if not error and tool_name in {"add_to_cart", "update_cart_item"}:
            metadata["checkout_form"] = {
                "product_id": str(tool_args.get("product_id") or ""),
                "quantity": self._positive_quantity(tool_args.get("quantity")),
                "size": str(tool_args.get("size") or ""),
                # Tat ca san pham da chon trong chat; don se chi gom nhung mon nay
                "items": self.memory.get_chat_lines(session_id, memory_owner),
            }
        return self._build_response(
            answer=answer,
            session_id=session_id,
            products=products,
            metadata=metadata or None,
        )

    async def preview_checkout_form(
        self,
        *,
        session_id: str,
        memory_owner: str,
        user_token: str,
        shipping_address: dict[str, Any],
        payment_method: str,
        coupon_code: str | None = None,
        product_id: str | None = None,
        quantity: int | None = None,
        size: str | None = None,
    ) -> dict[str, Any]:
        chat_lines = self.memory.get_chat_lines(session_id, memory_owner)
        size_value = (size or "").strip()
        # So luong tren bieu mau chi ap dung khi don co dung 1 san pham
        if product_id and quantity is not None and len(chat_lines) <= 1:
            update_args: dict[str, Any] = {
                "product_id": product_id,
                "quantity": self._positive_quantity(quantity),
            }
            if size_value:
                update_args["size"] = size_value
            update_result = await self._execute_tool("update_cart_item", update_args, user_token)
            update_error = self._format_tool_error(update_result)
            if update_error:
                return self._build_response(answer=update_error, session_id=session_id)
            self.memory.set_chat_line_quantity(
                session_id, memory_owner, product_id, self._positive_quantity(quantity), size_value
            )

        selection = self._chat_selection(session_id, memory_owner)
        if not selection and product_id:
            selection = [{"product_id": product_id, "size": size_value}]

        preview_args: dict[str, Any] = {
            "shipping_address": shipping_address,
            "payment_method": payment_method,
        }
        if selection:
            preview_args["items"] = selection
        if coupon_code:
            preview_args["coupon_code"] = coupon_code
        preview_result = await self._execute_tool(
            "preview_order_from_cart", preview_args, user_token
        )
        preview_error = self._format_tool_error(preview_result)
        if preview_error:
            return self._build_response(answer=preview_error, session_id=session_id)
        if not preview_result.get("confirmation_token"):
            return self._build_response(
                answer="Không thể tạo bản xem trước đơn hàng. Vui lòng kiểm tra lại giỏ hàng.",
                session_id=session_id,
            )

        pending_args = {"confirmation_token": preview_result["confirmation_token"]}
        self.memory.set_pending_action(
            session_id,
            memory_owner,
            {"tool_name": "create_order_from_preview", "args": pending_args},
        )
        confirmation = build_confirmation_payload(
            "create_order_from_preview", pending_args, preview_result
        )
        self._remember_response(
            session_id=session_id,
            memory_owner=memory_owner,
            user_message="Đã gửi biểu mẫu thông tin giao hàng.",
            answer=confirmation["message"],
        )
        return self._build_response(
            answer=confirmation["message"],
            session_id=session_id,
            confirmation=confirmation,
        )

    async def _resolve_cart_update(
        self,
        args: dict[str, Any],
        tool_results: list[tuple[str, dict[str, Any]]],
        user_token: str,
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None, str | None]:
        """Doi chieu de xuat update_cart_item voi gio that truoc khi hoi xac nhan.

        Model khong con ID that o luot sau (bo nho chi luu chu) nen hay bia ID.
        Lay dung product_id/size tu gio; khong xac dinh duoc thi hoi lai khach.
        """
        try:
            quantity = int(args.get("quantity"))
        except (TypeError, ValueError):
            quantity = -1
        if quantity < 0:
            return None, None, "Bạn muốn đổi thành số lượng bao nhiêu?"

        cart = next(
            (
                result
                for name, result in reversed(tool_results)
                if name == "get_my_cart" and isinstance(result, dict)
            ),
            None,
        )
        if cart is None:
            cart = await self._execute_tool("get_my_cart", {}, user_token)
        cart_error = self._format_tool_error(cart)
        if cart_error:
            return None, None, cart_error
        items = cart.get("items") if isinstance(cart, dict) else None
        if not items:
            message = cart.get("message") if isinstance(cart, dict) else None
            return None, None, str(message or "Giỏ hàng của bạn đang trống.")

        line, candidates = resolve_cart_line(items, args.get("product_id"), args.get("size"))
        if line is None:
            return None, None, cart_line_choice_message(candidates or items)
        if quantity == int(line.get("quantity") or 0):
            return (
                None,
                None,
                f"{line.get('name', 'Sản phẩm')} đã có số lượng {quantity} trong giỏ hàng rồi.",
            )

        resolved: dict[str, Any] = {
            "product_id": str(line.get("product_id") or ""),
            "quantity": quantity,
        }
        if str(line.get("size") or "").strip():
            resolved["size"] = str(line["size"]).strip()
        return resolved, line, None

    async def _prepare_sensitive_call(
        self,
        *,
        call: ToolCall,
        all_calls: list[ToolCall],
        tool_results: list[tuple[str, dict[str, Any]]],
        user_token: str,
        preview_items: list[dict[str, Any]] | None = None,
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None, str | None]:
        pending_args = dict(call.args)
        confirmation_context: dict[str, Any] | None = None
        if call.name == "update_cart_item":
            return await self._resolve_cart_update(pending_args, tool_results, user_token)
        if call.name != "create_order_from_preview":
            return pending_args, None, None

        for previous_name, previous_result in reversed(tool_results):
            if (
                previous_name == "preview_order_from_cart"
                and isinstance(previous_result, dict)
                and previous_result.get("confirmation_token")
            ):
                confirmation_context = previous_result
                pending_args = {
                    "confirmation_token": previous_result["confirmation_token"]
                }
                break

        if confirmation_context is None:
            preview_call = next(
                (item for item in all_calls if item.name == "preview_order_from_cart"),
                None,
            )
            if preview_call is not None:
                preview_args = dict(preview_call.args)
                if preview_items:
                    preview_args["items"] = preview_items
                preview_result = await self._execute_tool(
                    "preview_order_from_cart", preview_args, user_token
                )
                tool_results.append(("preview_order_from_cart", preview_result))
                preview_error = self._format_tool_error(preview_result)
                if preview_error:
                    return None, None, preview_error
                if preview_result.get("confirmation_token"):
                    confirmation_context = preview_result
                    pending_args = {
                        "confirmation_token": preview_result["confirmation_token"]
                    }

        if confirmation_context is None:
            return (
                None,
                None,
                "Mình chưa có bản xem trước hợp lệ để tạo đơn. Vui lòng cung cấp địa chỉ, "
                "phương thức thanh toán và yêu cầu xem trước lại.",
            )
        return pending_args, confirmation_context, None

    async def chat(
        self,
        session_id: str,
        user_message: str,
        user_token: str | None = None,
        owner_key: str | None = None,
        event_callback: EventCallback | None = None,
    ) -> dict[str, Any]:
        memory_owner = owner_key or session_id

        pending_action = self.memory.get_pending_action(session_id, memory_owner)
        if pending_action:
            if pending_action.get("tool_name") not in SENSITIVE_TOOLS:
                self.memory.clear_pending_action(session_id, memory_owner)
                answer = "Thao tác đang chờ không hợp lệ hoặc không nằm trong phạm vi AI Agent."
                self._remember_response(
                    session_id=session_id,
                    memory_owner=memory_owner,
                    user_message=user_message,
                    answer=answer,
                )
                return self._build_response(answer=answer, session_id=session_id)
            size_options = normalize_size_options(pending_action.get("size_options"))
            if pending_action.get("tool_name") == "add_to_cart" and size_options:
                chosen_size = parse_size_choice(user_message, size_options)
                if chosen_size:
                    # Khach da chon size tren the xac nhan (hoac go "size 41"):
                    # day la lua chon ro rang cua khach, thuc hien thao tac dang cho.
                    pending_action = {
                        **pending_action,
                        "args": {**(pending_action.get("args") or {}), "size": chosen_size},
                    }
                    response = await self._handle_confirmed_pending_action(
                        session_id=session_id,
                        memory_owner=memory_owner,
                        user_token=user_token,
                        pending_action=pending_action,
                    )
                    self._remember_response(
                        session_id=session_id,
                        memory_owner=memory_owner,
                        user_message=user_message,
                        answer=response["answer"],
                    )
                    return response
                if is_confirmation_message(user_message):
                    answer = (
                        "Bạn chọn size trước khi xác nhận nhé. Size có sẵn: "
                        + ", ".join(size_options)
                        + "."
                    )
                    confirmation = pending_action.get("confirmation")
                    self._remember_response(
                        session_id=session_id,
                        memory_owner=memory_owner,
                        user_message=user_message,
                        answer=answer,
                    )
                    return self._build_response(
                        answer=answer,
                        session_id=session_id,
                        confirmation=confirmation if isinstance(confirmation, dict) else None,
                    )
            if is_confirmation_message(user_message):
                response = await self._handle_confirmed_pending_action(
                    session_id=session_id,
                    memory_owner=memory_owner,
                    user_token=user_token,
                    pending_action=pending_action,
                )
                self._remember_response(
                    session_id=session_id,
                    memory_owner=memory_owner,
                    user_message=user_message,
                    answer=response["answer"],
                )
                return response
            if is_rejection_message(user_message):
                self.memory.clear_pending_action(session_id, memory_owner)
                answer = "Mình đã hủy thao tác đang chờ xác nhận."
                self._remember_response(
                    session_id=session_id,
                    memory_owner=memory_owner,
                    user_message=user_message,
                    answer=answer,
                )
                return self._build_response(answer=answer, session_id=session_id)

        if contains_user_lookup_request(user_message):
            answer = (
                "Mình không thể tra cứu hồ sơ hoặc thông tin cá nhân. Mình chỉ có thể xem "
                "giỏ hàng và đơn hàng của chính tài khoản đang đăng nhập qua backend."
            )
            self._remember_response(
                session_id=session_id,
                memory_owner=memory_owner,
                user_message=user_message,
                answer=answer,
            )
            return self._build_response(answer=answer, session_id=session_id)

        if contains_order_lookup_request(user_message) and not user_token:
            answer = "Bạn cần đăng nhập để mình xem đơn hàng thuộc tài khoản của bạn."
            self._remember_response(
                session_id=session_id,
                memory_owner=memory_owner,
                user_message=user_message,
                answer=answer,
            )
            return self._build_response(answer=answer, session_id=session_id)

        if is_checkout_request(user_message):
            response = await self._checkout_form_response(
                session_id=session_id, memory_owner=memory_owner, user_token=user_token
            )
            self._remember_response(
                session_id=session_id,
                memory_owner=memory_owner,
                user_message=user_message,
                answer=response["answer"],
            )
            return response

        direct_action = parse_direct_action(user_message)
        if direct_action:
            action_name = direct_action["action"]
            action_args = direct_action.get("args", {})
            if action_name in DISABLED_AGENT_TOOLS:
                answer = (
                    "Thao tác này không nằm trong phạm vi AI Agent. Bạn vui lòng thực hiện "
                    "tại giỏ hàng, Checkout hoặc trang Đơn hàng trên website."
                )
            elif action_name not in TOOL_EXECUTOR_MAP:
                answer = "Yêu cầu thao tác không hợp lệ hoặc không được AI Agent hỗ trợ."
            elif action_name == "create_order_from_preview":
                answer = (
                    "Tạo đơn phải bắt đầu bằng bản xem trước từ giỏ hàng. "
                    "Mã xác nhận nội bộ không được nhận trực tiếp từ giao diện."
                )
            elif action_name in SENSITIVE_TOOLS:
                if not user_token:
                    answer = "Bạn cần đăng nhập trước khi thực hiện thao tác này."
                else:
                    pending, confirmation = await self._build_pending_confirmation(
                        action_name, action_args, None, user_token
                    )
                    self.memory.set_pending_action(session_id, memory_owner, pending)
                    self._remember_response(
                        session_id=session_id,
                        memory_owner=memory_owner,
                        user_message=user_message,
                        answer=confirmation["message"],
                    )
                    return self._build_response(
                        answer=confirmation["message"],
                        session_id=session_id,
                        confirmation=confirmation,
                    )
            else:
                result = await self._execute_tool(action_name, action_args, user_token)
                answer = (
                    self._format_tool_error(result)
                    or format_structured_tool_result(action_name, result)
                    or "Đã xử lý yêu cầu của bạn."
                )
                products = extract_product_cards(action_name, result)
                metadata = self._extract_metadata([(action_name, result)])
                self._remember_response(
                    session_id=session_id,
                    memory_owner=memory_owner,
                    user_message=user_message,
                    answer=answer,
                )
                return self._build_response(
                    answer=answer,
                    session_id=session_id,
                    products=products,
                    metadata=metadata or None,
                )

            self._remember_response(
                session_id=session_id,
                memory_owner=memory_owner,
                user_message=user_message,
                answer=answer,
            )
            return self._build_response(answer=answer, session_id=session_id)

        history = self.memory.get_history(session_id, memory_owner)
        messages = self._build_messages(history, user_message)
        await self._emit(
            event_callback,
            {"type": "status", "message": "Đang phân tích yêu cầu..."},
        )

        # Câu hỏi kiến thức/chính sách: tra RAG trước rồi đưa vào ngữ cảnh, vì
        # model nhỏ hay trả lời theo trí nhớ và bịa ra chính sách. Bước này chỉ
        # THÊM ngữ cảnh, không chặn tool: model vẫn gọi được tool sản phẩm.
        if is_knowledge_question(user_message):
            await self._emit(
                event_callback,
                {
                    "type": "status",
                    "message": "Đang tra kho tri thức...",
                    "tool": "search_knowledge_base",
                },
            )
            rag_result = await self._execute_tool(
                "search_knowledge_base", {"query": user_message}, user_token
            )
            # RAG lỗi hoặc không có kết quả thì bỏ qua, model vẫn chạy bình thường.
            knowledge_context = format_knowledge_context(rag_result)
            if knowledge_context:
                messages.insert(-1, {"role": "system", "content": knowledge_context})

        async def emit_text(text: str) -> None:
            await self._emit(event_callback, {"type": "token", "text": text})

        try:
            response = await self._generate(
                messages,
                tools=tool_declarations_for(user_token),
                on_text=emit_text if event_callback else None,
            )
        except asyncio.TimeoutError:
            return self._timeout_fallback(
                session_id=session_id,
                memory_owner=memory_owner,
                user_message=user_message,
            )
        except LLMProviderError as exc:
            return self._provider_error_fallback(
                session_id=session_id,
                memory_owner=memory_owner,
                user_message=user_message,
                error=exc,
            )

        if response.blocked_message:
            self._remember_response(
                session_id=session_id,
                memory_owner=memory_owner,
                user_message=user_message,
                answer=response.blocked_message,
            )
            return self._build_response(
                answer=response.blocked_message, session_id=session_id
            )

        tool_results: list[tuple[str, dict[str, Any]]] = []
        iteration = 0
        # Model danh dau search_products voi next_action khac "view" nghia la con
        # buoc tiep theo; khi do khong duoc tra loi bang cau dung san.
        search_followup_expected = False
        while iteration < MAX_TOOL_ITERATIONS and response.tool_calls:
            messages.append(response.assistant_message)
            sensitive_call = next(
                (call for call in response.tool_calls if call.name in SENSITIVE_TOOLS),
                None,
            )
            if sensitive_call is not None:
                if not user_token:
                    answer = "Bạn cần đăng nhập trước khi thực hiện thao tác này."
                    self._remember_response(
                        session_id=session_id,
                        memory_owner=memory_owner,
                        user_message=user_message,
                        answer=answer,
                    )
                    return self._build_response(answer=answer, session_id=session_id)
                pending_args, context, error = await self._prepare_sensitive_call(
                    call=sensitive_call,
                    all_calls=response.tool_calls,
                    tool_results=tool_results,
                    user_token=user_token,
                    preview_items=self._chat_selection(session_id, memory_owner),
                )
                if error:
                    self._remember_response(
                        session_id=session_id,
                        memory_owner=memory_owner,
                        user_message=user_message,
                        answer=error,
                    )
                    return self._build_response(answer=error, session_id=session_id)
                assert pending_args is not None
                pending, confirmation = await self._build_pending_confirmation(
                    sensitive_call.name, pending_args, context, user_token
                )
                self.memory.set_pending_action(session_id, memory_owner, pending)
                self._remember_response(
                    session_id=session_id,
                    memory_owner=memory_owner,
                    user_message=user_message,
                    answer=confirmation["message"],
                )
                return self._build_response(
                    answer=confirmation["message"],
                    session_id=session_id,
                    confirmation=confirmation,
                )

            for call in response.tool_calls:
                logger.info("Tool call: %s | keys=%s", call.name, sorted(call.args.keys()))
                await self._emit(
                    event_callback,
                    {
                        "type": "status",
                        "message": "Đang truy xuất dữ liệu...",
                        "tool": call.name,
                    },
                )
            executed_results = await asyncio.gather(
                *(
                    self._execute_tool(
                        call.name,
                        self._scope_preview_args(call.name, call.args, session_id, memory_owner),
                        user_token,
                    )
                    for call in response.tool_calls
                )
            )

            for call, tool_result in zip(response.tool_calls, executed_results):
                tool_results.append((call.name, tool_result))
                logger.info(
                    "Tool result [%s] keys=%s",
                    call.name,
                    sorted(tool_result.keys()) if isinstance(tool_result, dict) else [],
                )
                model_tool_result = slim_tool_result_for_model(call.name, tool_result)
                messages.append(tool_result_message(call, model_tool_result))

            tool_error = next(
                (
                    self._format_tool_error(result)
                    for _, result in tool_results
                    if self._format_tool_error(result)
                ),
                None,
            )
            if tool_error:
                self._remember_response(
                    session_id=session_id,
                    memory_owner=memory_owner,
                    user_message=user_message,
                    answer=tool_error,
                )
                return self._build_response(answer=tool_error, session_id=session_id)

            cart_proposal = next(
                (
                    (call, result, (result.get("products") or [])[0])
                    for call, (_, result) in zip(response.tool_calls, tool_results)
                    if call.name == "search_products"
                    and call.args.get("next_action") == "add_to_cart"
                    and isinstance(result, dict)
                    and len(result.get("products") or []) == 1
                ),
                None,
            )
            if cart_proposal is not None:
                call, search_result, product = cart_proposal
                if not user_token:
                    answer = "Bạn cần đăng nhập trước khi thêm sản phẩm vào giỏ hàng."
                    self._remember_response(
                        session_id=session_id,
                        memory_owner=memory_owner,
                        user_message=user_message,
                        answer=answer,
                    )
                    return self._build_response(answer=answer, session_id=session_id)
                pending_args = {
                    "product_id": str(product.get("product_id") or ""),
                    "quantity": self._positive_quantity(
                        call.args.get("requested_quantity")
                    ),
                }
                pending, confirmation = await self._build_pending_confirmation(
                    "add_to_cart", pending_args, product, user_token
                )
                self.memory.set_pending_action(session_id, memory_owner, pending)
                self._remember_response(
                    session_id=session_id,
                    memory_owner=memory_owner,
                    user_message=user_message,
                    answer=confirmation["message"],
                )
                return self._build_response(
                    answer=confirmation["message"],
                    session_id=session_id,
                    products=extract_product_cards("search_products", search_result),
                    confirmation=confirmation,
                )

            preview_context = next(
                (
                    result
                    for name, result in reversed(tool_results)
                    if name == "preview_order_from_cart"
                    and isinstance(result, dict)
                    and result.get("confirmation_token")
                ),
                None,
            )
            if preview_context is not None:
                pending_args = {"confirmation_token": preview_context["confirmation_token"]}
                self.memory.set_pending_action(
                    session_id,
                    memory_owner,
                    {"tool_name": "create_order_from_preview", "args": pending_args},
                )
                confirmation = build_confirmation_payload(
                    "create_order_from_preview", pending_args, preview_context
                )
                self._remember_response(
                    session_id=session_id,
                    memory_owner=memory_owner,
                    user_message=user_message,
                    answer=confirmation["message"],
                )
                return self._build_response(
                    answer=confirmation["message"],
                    session_id=session_id,
                    confirmation=confirmation,
                )

            search_followup_expected = search_followup_expected or any(
                call.name == "search_products" and call.args.get("next_action") != "view"
                for call in response.tool_calls
            )
            search_is_final = not search_followup_expected and not (
                is_advisory_product_question(user_message)
            )
            cart_followup_expected = is_cart_change_request(user_message) and any(
                name == "get_my_cart" and isinstance(result, dict) and result.get("items")
                for name, result in tool_results
            )
            formatted_results = [
                format_structured_tool_result(name, result, search_is_final)
                for name, result in tool_results
            ]
            if (
                formatted_results
                and all(formatted_results)
                and not cart_followup_expected
            ):
                answer = "\n\n".join(str(item) for item in formatted_results)
                products: list[dict[str, Any]] = []
                for tool_name, tool_result in tool_results:
                    products.extend(extract_product_cards(tool_name, tool_result))
                metadata = self._extract_metadata(tool_results)
                self._remember_response(
                    session_id=session_id,
                    memory_owner=memory_owner,
                    user_message=user_message,
                    answer=answer,
                )
                return self._build_response(
                    answer=answer,
                    session_id=session_id,
                    products=products,
                    metadata=metadata or None,
                )

            try:
                await self._emit(
                    event_callback,
                    {"type": "status", "message": "Đang tổng hợp câu trả lời..."},
                )
                response = await self._generate(
                    messages,
                    tools=tool_declarations_for(user_token),
                    on_text=emit_text if event_callback else None,
                )
            except asyncio.TimeoutError:
                return self._timeout_fallback(
                    session_id=session_id,
                    memory_owner=memory_owner,
                    user_message=user_message,
                )
            except LLMProviderError as exc:
                return self._provider_error_fallback(
                    session_id=session_id,
                    memory_owner=memory_owner,
                    user_message=user_message,
                    error=exc,
                )
            if response.blocked_message:
                self._remember_response(
                    session_id=session_id,
                    memory_owner=memory_owner,
                    user_message=user_message,
                    answer=response.blocked_message,
                )
                return self._build_response(
                    answer=response.blocked_message, session_id=session_id
                )
            iteration += 1

        preview_context = next(
            (
                result
                for name, result in reversed(tool_results)
                if name == "preview_order_from_cart"
                and isinstance(result, dict)
                and result.get("confirmation_token")
            ),
            None,
        )
        if preview_context is not None:
            pending_args = {"confirmation_token": preview_context["confirmation_token"]}
            self.memory.set_pending_action(
                session_id,
                memory_owner,
                {"tool_name": "create_order_from_preview", "args": pending_args},
            )
            confirmation = build_confirmation_payload(
                "create_order_from_preview", pending_args, preview_context
            )
            self._remember_response(
                session_id=session_id,
                memory_owner=memory_owner,
                user_message=user_message,
                answer=confirmation["message"],
            )
            return self._build_response(
                answer=confirmation["message"],
                session_id=session_id,
                confirmation=confirmation,
            )

        final_text = response.text.strip() or "Xin lỗi, tôi không thể xử lý yêu cầu này. Vui lòng thử lại."
        self._remember_response(
            session_id=session_id,
            memory_owner=memory_owner,
            user_message=user_message,
            answer=final_text,
        )
        products: list[dict[str, Any]] = []
        for tool_name, tool_result in tool_results:
            products.extend(extract_product_cards(tool_name, tool_result))
        metadata = self._extract_metadata(tool_results)
        return self._build_response(
            answer=final_text,
            session_id=session_id,
            products=products,
            metadata=metadata or None,
        )
