import hmac
import os
import uuid

from fastapi import FastAPI, Header, HTTPException, Response, Query
from fastapi.responses import StreamingResponse
from app.streaming import MOCK_RESPONSE, TOOL_INPUT, stream_mock_response

from app.models import (
    MessagesRequest,
    MessagesResponse,
    TextBlock,
    TokenUsage,
    ToolUseBlock,
)

app = FastAPI(
    title="Local Mock LLM API",
    version="0.1.0",
    description="Mock Anthropic-compatible LLM API for Claude Code testing",
)

MOCK_TOKEN = os.environ.get("MOCK_LLM_TOKEN")
if not MOCK_TOKEN:
    raise RuntimeError("Set MOCK_LLM_TOKEN to a disposable mock credential")


def scripted_reply(request: MessagesRequest) -> tuple[str, str | None]:
    """Decide the reply from the conversation alone: a text, or the name of a tool to call.

    Shown a tool result, report it, as a failure if it is marked as one. Offered
    lab_echo and shown no result, ask for lab_echo. Otherwise give the fixed reply.
    """
    last = request.messages[-1].content
    for block in last if isinstance(last, list) else []:
        if block.get("type") == "tool_result":
            result = block.get("content")
            parts = result if isinstance(result, list) else [{"text": result}]
            text = "".join(part["text"] for part in parts
                           if isinstance(part, dict) and isinstance(part.get("text"), str))
            # The text is echoed, so make sure it can be encoded.
            text = text.encode("utf-8", "replace").decode("utf-8")
            if block.get("is_error") is True:
                return f"MOCK_TOOL_FAILED — lab_echo did not run: {text}", None
            return f"MOCK_TOOL_OK — lab_echo returned: {text}", None
    for tool in request.tools or []:
        name = tool.get("name")
        if isinstance(name, str) and (name == "lab_echo" or name.endswith("__lab_echo")):
            return "", name
    return MOCK_RESPONSE, None


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "mock-llm",
        "version": "0.1.0",
    }


@app.post("/v1/messages")
def create_message(
    request: MessagesRequest,
    response: Response,
    authorization: str | None = Header(default=None),
    delay: float = Query(default=0.15, ge=0.0, le=10.0),
):
    expected = f"Bearer {MOCK_TOKEN}"

    if authorization is None or not hmac.compare_digest(
        authorization, expected
    ):
        raise HTTPException(
            status_code=401,
            detail={
                "type": "authentication_error",
                "message": "Invalid mock credential",
            },
        )

    text, tool = scripted_reply(request)

    if request.stream:
        return StreamingResponse(
        stream_mock_response(request.model, delay=delay, text=text, tool=tool),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "request-id": str(uuid.uuid4()),
        },
    )

    response.headers["request-id"] = str(uuid.uuid4())

    return MessagesResponse(
        id=f"msg_mock_{uuid.uuid4().hex[:12]}",
        model=request.model,
        delay=delay,
        content=[
            TextBlock(text=text) if tool is None else
            ToolUseBlock(id=f"toolu_mock_{uuid.uuid4().hex[:12]}", name=tool, input=TOOL_INPUT)
        ],
        stop_reason="end_turn" if tool is None else "tool_use",
        usage=TokenUsage(input_tokens=10, output_tokens=8),
    )
