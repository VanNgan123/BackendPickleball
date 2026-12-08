"""FastAPI entry point for the chatbot agent."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from src.agent import AgentRunner
from src.config import MODEL_WARMUP, public_ai_config
from src.llm_provider import LLMProviderError
from src.memory import memory_store
from src.scope import AGENT_DISPLAY_NAME

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting %s...", AGENT_DISPLAY_NAME)
    app.state.agent = AgentRunner(memory=memory_store)
    app.state.model_loaded = False
    app.state.warmup_error = None

    async def warm_up_model() -> None:
        try:
            await app.state.agent.warm_up()
            app.state.model_loaded = True
            logger.info("Local model warm-up completed.")
        except Exception as exc:
            app.state.warmup_error = str(exc)
            logger.warning("Local model warm-up failed: %s", exc)

    warmup_task = asyncio.create_task(warm_up_model()) if MODEL_WARMUP else None
    logger.info("Agent ready.")
    yield
    if warmup_task and not warmup_task.done():
        warmup_task.cancel()
        await asyncio.gather(warmup_task, return_exceptions=True)
    logger.info("Agent server stopping...")


app = FastAPI(
    title=AGENT_DISPLAY_NAME,
    description="AI agent for Pickleball product advice with tool calling and RAG.",
    version="1.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:5173",
        "http://localhost",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str | None = Field(default=None)


class ChatResponse(BaseModel):
    answer: str
    session_id: str
    products: list[dict] = Field(default_factory=list)
    confirmation: dict | None = None
    metadata: dict | None = None


class ClearRequest(BaseModel):
    session_id: str


class ShippingAddressInput(BaseModel):
    fullName: str = Field(..., min_length=2, max_length=100)
    phone: str = Field(..., pattern=r"^[0-9]{10,11}$")
    address: str = Field(..., min_length=1, max_length=300)
    ward: str = Field(default="", max_length=100)
    district: str = Field(default="", max_length=100)
    city: str = Field(default="", max_length=100)


class CheckoutPreviewRequest(BaseModel):
    session_id: str
    shipping_address: ShippingAddressInput
    payment_method: str = Field(pattern=r"^(COD|ZaloPay)$")
    coupon_code: str | None = Field(default=None, max_length=50)
    product_id: str | None = Field(default=None, max_length=100)
    quantity: int | None = Field(default=None, ge=1, le=99)
    size: str | None = Field(default=None, max_length=20)


def _identity(request: Request, session_id: str) -> tuple[str | None, str]:
    auth_header = request.headers.get("Authorization", "")
    user_token = auth_header if auth_header.startswith("Bearer ") else None
    owner_key = (
        hashlib.sha256(auth_header.encode("utf-8")).hexdigest()
        if user_token
        else f"anonymous:{session_id}"
    )
    return user_token, owner_key


def _sse(event: dict) -> str:
    event_type = str(event.get("type") or "message")
    return f"event: {event_type}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"


@app.get("/", tags=["Health"])
async def health_check():
    return {
        "status": "ok",
        "service": AGENT_DISPLAY_NAME,
        "version": "1.1.0",
        "sessions_active": memory_store.session_count(),
        "ai": public_ai_config(),
        "model_loaded": getattr(app.state, "model_loaded", False),
        "warmup_error": getattr(app.state, "warmup_error", None),
    }


@app.post("/agent/chat", response_model=ChatResponse, tags=["Agent"])
async def agent_chat(request: Request, body: ChatRequest):
    session_id = body.session_id or str(uuid.uuid4())
    user_token, owner_key = _identity(request, session_id)

    logger.info(
        "[Chat] session=%s | auth=%s | message_length=%s",
        session_id,
        "yes" if user_token else "no",
        len(body.message.strip()),
    )

    try:
        agent: AgentRunner = request.app.state.agent
        payload = await agent.chat(
            session_id=session_id,
            user_message=body.message.strip(),
            user_token=user_token,
            owner_key=owner_key,
        )
        payload["session_id"] = session_id
        return payload
    except PermissionError:
        raise HTTPException(
            status_code=403,
            detail="Bạn không có quyền sử dụng session này.",
        )
    except TimeoutError:
        raise HTTPException(
            status_code=504,
            detail="Trợ lý đang xử lý chậm hơn dự kiến. Vui lòng thử lại sau vài giây.",
        )
    except LLMProviderError as exc:
        logger.exception("AI provider error: %s", exc)
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        )
    except Exception as e:
        logger.exception("Chat processing error: %s", e)
        raise HTTPException(
            status_code=500,
            detail="Đã xảy ra lỗi khi xử lý yêu cầu. Vui lòng thử lại.",
        )


@app.post("/agent/checkout/preview", response_model=ChatResponse, tags=["Agent"])
async def agent_checkout_preview(request: Request, body: CheckoutPreviewRequest):
    user_token, owner_key = _identity(request, body.session_id)
    if not user_token:
        raise HTTPException(status_code=401, detail="Bạn cần đăng nhập để đặt hàng.")
    try:
        agent: AgentRunner = request.app.state.agent
        return await agent.preview_checkout_form(
            session_id=body.session_id,
            memory_owner=owner_key,
            user_token=user_token,
            shipping_address=body.shipping_address.model_dump(),
            payment_method=body.payment_method,
            coupon_code=body.coupon_code,
            product_id=body.product_id,
            quantity=body.quantity,
            size=body.size,
        )
    except PermissionError:
        raise HTTPException(status_code=403, detail="Bạn không có quyền sử dụng session này.")


@app.post("/agent/chat/stream", tags=["Agent"])
async def agent_chat_stream(request: Request, body: ChatRequest):
    session_id = body.session_id or str(uuid.uuid4())
    user_token, owner_key = _identity(request, session_id)
    queue: asyncio.Queue[dict | None] = asyncio.Queue()
    started_at = time.perf_counter()
    first_token_ms: int | None = None
    tool_calls: list[str] = []

    async def emit(event: dict) -> None:
        nonlocal first_token_ms
        if event.get("type") == "token" and first_token_ms is None:
            first_token_ms = round((time.perf_counter() - started_at) * 1000)
        tool_name = event.get("tool")
        if event.get("type") == "status" and tool_name and tool_name not in tool_calls:
            tool_calls.append(str(tool_name))
        await queue.put(event)

    async def run_agent() -> None:
        try:
            agent: AgentRunner = request.app.state.agent
            payload = await agent.chat(
                session_id=session_id,
                user_message=body.message.strip(),
                user_token=user_token,
                owner_key=owner_key,
                event_callback=emit,
            )
            payload["session_id"] = session_id
            metadata = dict(payload.get("metadata") or {})
            metadata["total_ms"] = round((time.perf_counter() - started_at) * 1000)
            metadata["first_token_ms"] = first_token_ms
            metadata["tool_calls"] = tool_calls
            payload["metadata"] = metadata
            await emit({"type": "result", "payload": payload})
        except PermissionError:
            await emit({"type": "error", "message": "Bạn không có quyền sử dụng session này."})
        except (TimeoutError, asyncio.TimeoutError):
            await emit({"type": "error", "message": "Trợ lý đang xử lý chậm hơn dự kiến. Vui lòng thử lại."})
        except LLMProviderError as exc:
            logger.exception("Streaming AI provider error: %s", exc)
            await emit({"type": "error", "message": str(exc)})
        except Exception as exc:
            logger.exception("Streaming chat error: %s", exc)
            await emit({"type": "error", "message": "Đã xảy ra lỗi khi xử lý yêu cầu."})
        finally:
            await queue.put(None)

    async def event_stream():
        task = asyncio.create_task(run_agent())
        last_keep_alive = time.monotonic()
        try:
            yield _sse({"type": "session", "session_id": session_id})
            while True:
                if await request.is_disconnected():
                    task.cancel()
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=0.5)
                except asyncio.TimeoutError:
                    if time.monotonic() - last_keep_alive >= 15:
                        yield ": keep-alive\n\n"
                        last_keep_alive = time.monotonic()
                    continue
                if event is None:
                    break
                yield _sse(event)
        finally:
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/agent/clear", tags=["Agent"])
async def clear_session(request: Request, body: ClearRequest):
    auth_header = request.headers.get("Authorization", "")
    owner_key = (
        hashlib.sha256(auth_header.encode("utf-8")).hexdigest()
        if auth_header.startswith("Bearer ")
        else f"anonymous:{body.session_id}"
    )
    try:
        memory_store.clear(body.session_id, owner_key)
    except PermissionError:
        raise HTTPException(
            status_code=403,
            detail="Bạn không có quyền xóa session này.",
        )
    return {"status": "ok", "message": f"Đã xóa lịch sử session {body.session_id}"}
