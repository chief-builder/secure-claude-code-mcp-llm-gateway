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

# The tools the script calls, in this order, and what it calls each with. The second
# is a tool of GitHub's server, asked to read one small file of a public repository.
ECHO, FILE = "lab_echo", "get_file_contents"
SCRIPT = {ECHO: TOOL_INPUT, FILE: {"owner": "octocat", "repo": "Hello-World", "path": "README"}}

MOCK_TOKEN = os.environ.get("MOCK_LLM_TOKEN")
if not MOCK_TOKEN:
    raise RuntimeError("Set MOCK_LLM_TOKEN to a disposable mock credential")


def scripted(name) -> str | None:
    """The script's own name for an offered tool, if it is one of the script's two."""
    for tool in SCRIPT:
        if isinstance(name, str) and (name == tool or name.endswith("__" + tool)):
            return tool
    return None


def result_text(block) -> str:
    result = block.get("content")
    parts = result if isinstance(result, list) else [{"text": result}]
    text = "".join(part["text"] for part in parts if isinstance(part, dict) and isinstance(part.get("text"), str))
    # The text is echoed, so make sure it can be encoded.
    return text.encode("utf-8", "replace").decode("utf-8")


def scripted_reply(request: MessagesRequest) -> tuple[str, str | None, dict]:
    """Decide the reply from the conversation alone: a text, or a tool to call and what to call it with.

    Offered lab_echo and shown no result, ask for lab_echo. Shown its result, and
    offered get_file_contents as well, ask for that. Shown any other result, report
    what the tools returned, or the failure if the result is marked as one.
    Otherwise give the fixed reply.
    """
    # Which tool each earlier call was for, and what each earlier call returned.
    asked, returned = {}, {}
    for message in request.messages:
        for block in message.content if isinstance(message.content, list) else []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use" and scripted(block.get("name")):
                asked[str(block.get("id"))] = scripted(block.get("name"))
            elif block.get("type") == "tool_result":
                returned[asked.get(str(block.get("tool_use_id")), ECHO)] = result_text(block)
    offered = {scripted(tool.get("name")): tool.get("name") for tool in request.tools or []}
    last = request.messages[-1].content
    for block in last if isinstance(last, list) else []:
        if block.get("type") == "tool_result":
            tool = asked.get(str(block.get("tool_use_id")), ECHO)
            if block.get("is_error") is True:
                return f"MOCK_TOOL_FAILED — {tool} did not run: {result_text(block)}", None, {}
            if tool == ECHO and FILE in offered:
                return "", offered[FILE], SCRIPT[FILE]
            if tool == ECHO:
                return f"MOCK_TOOL_OK — {ECHO} returned: {returned.get(ECHO, '')}", None, {}
            return (f"MOCK_TOOL_OK — {ECHO} returned: {returned.get(ECHO, '')}\n"
                    f"MOCK_TOOL_OK — {FILE} returned: {returned.get(FILE, '')}"), None, {}
    if ECHO in offered:
        return "", offered[ECHO], SCRIPT[ECHO]
    return MOCK_RESPONSE, None, {}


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

    text, tool, tool_input = scripted_reply(request)

    if request.stream:
        return StreamingResponse(
        stream_mock_response(request.model, delay=delay, text=text, tool=tool, tool_input=tool_input),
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
            ToolUseBlock(id=f"toolu_mock_{uuid.uuid4().hex[:12]}", name=tool, input=tool_input)
        ],
        stop_reason="end_turn" if tool is None else "tool_use",
        usage=TokenUsage(input_tokens=10, output_tokens=8),
    )
