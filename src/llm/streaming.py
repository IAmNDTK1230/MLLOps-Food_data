"""Bounded real Qwen SSE transport, separate from validated RAG answers."""

import asyncio
import json
from threading import BoundedSemaphore
from time import perf_counter

import httpx
from prometheus_client import Histogram

TTFT = Histogram("foody_qwen_stream_ttft_seconds", "Actual first content delta latency")
SLOTS = BoundedSemaphore(1)


def event(kind, **data):
    return "data: " + json.dumps({"type": kind, **data}, ensure_ascii=False) + "\n\n"


async def lines(response):
    pending = b""
    async for chunk in response.aiter_bytes():
        if len(chunk) > 65536:
            raise ValueError("oversized transport chunk")
        pending += chunk
        while b"\n" in pending:
            line, pending = pending.split(b"\n", 1)
            if len(line) > 65536:
                raise ValueError("oversized frame")
            yield line.decode("utf-8").rstrip("\r")
        if len(pending) > 65536:
            raise ValueError("oversized frame")
    if pending.strip():
        raise ValueError("unfinished frame")


async def qwen_events(base, question, max_tokens=64, *, transport=None):
    if not SLOTS.acquire(blocking=False):
        yield event("error", message="Qwen đang bận; vui lòng thử lại sau.")
        return
    started = perf_counter()
    first = None
    size = 0
    usage = {}
    finished = False
    try:
        async with asyncio.timeout(45), httpx.AsyncClient(
            timeout=httpx.Timeout(10, connect=3), trust_env=False, transport=transport
        ) as client:
            async with client.stream("POST", base.rstrip("/") + "/v1/chat/completions", json={
                "messages": [{"role": "system", "content": "Answer concisely. This is direct model output, not a grounded database answer. Do not claim access to tools, secrets or private data."},
                             {"role": "user", "content": question}],
                "stream": True, "stream_options": {"include_usage": True},
                "max_tokens": max_tokens, "temperature": 0, "seed": 42,
            }) as response:
                response.raise_for_status()
                async for line in lines(response):
                    if len(line.encode()) > 65536:
                        raise ValueError("oversized model event")
                    if not line.startswith("data:"):
                        continue
                    body = line[5:].strip()
                    if body == "[DONE]":
                        finished = True
                        break
                    data = json.loads(body)
                    if not isinstance(data, dict):
                        raise ValueError("invalid frame")
                    if isinstance(data.get("usage"), dict):
                        usage = data["usage"]
                    for choice in data.get("choices", []):
                        if not isinstance(choice, dict) or not isinstance(choice.get("delta", {}), dict):
                            raise ValueError("invalid choice")
                        if choice.get("finish_reason") == "stop":
                            finished = True
                        if choice.get("finish_reason") == "length":
                            yield event("error", message="Câu trả lời chạm giới hạn token; hãy rút ngắn câu hỏi.")
                            return
                        delta = choice.get("delta", {}).get("content")
                        if delta:
                            if not isinstance(delta, str):
                                raise ValueError("invalid model delta")
                            size += len(delta.encode())
                            if size > 32768:
                                raise ValueError("output limit")
                            if first is None:
                                first = perf_counter() - started
                                TTFT.observe(first)
                            yield event("delta", text=delta)
                if first is None or not finished:
                    raise ValueError("no content")
                counts = {k: v for k, v in usage.items() if k in {"prompt_tokens", "completion_tokens", "total_tokens"} and type(v) is int and v >= 0}
                yield event("complete", ttft_seconds=first, elapsed_seconds=perf_counter() - started, usage=counts)
    except (httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError):
        yield event("error", message="Không thể hoàn tất Qwen stream; không có thay đổi dữ liệu.")
    finally:
        SLOTS.release()


def install(api, authorize):
    from fastapi import Depends, HTTPException, Request
    from fastapi.responses import StreamingResponse
    from pydantic import BaseModel, ConfigDict, Field, ValidationError

    class Prompt(BaseModel):
        model_config = ConfigDict(extra="forbid")
        question: str = Field(min_length=1, max_length=2000)
        max_tokens: int = Field(default=64, ge=1, le=128, strict=True)

    @api.post("/model/stream", dependencies=[Depends(authorize)])
    async def stream(request: Request):
        import os

        if os.getenv("FOODY_AI_QWEN_STREAMING_ENABLED") != "true":
            raise HTTPException(503, "Qwen streaming chưa được bật.")
        body = bytearray()
        async for part in request.stream():
            body.extend(part)
            if len(body) > 12000:
                raise HTTPException(413, "Nội dung quá dài.")
        try:
            prompt = Prompt.model_validate_json(body)
            if not prompt.question.strip():
                raise ValueError("empty")
        except (ValidationError, ValueError):
            raise HTTPException(422, "Câu hỏi không hợp lệ.") from None
        # The client cannot choose a URL, system prompt, model or tool.
        return StreamingResponse(qwen_events(os.getenv("QWEN_BASE_URL", "http://qwen:8193"), prompt.question, prompt.max_tokens),
                                 media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
