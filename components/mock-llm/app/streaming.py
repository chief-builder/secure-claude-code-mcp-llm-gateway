import json
import uuid
from collections.abc import AsyncIterator

import asyncio


MOCK_RESPONSE = "MOCK_OK — Local inference working"
TOOL_INPUT = {"text": "MOCK_TOOL_CALL"}


def sse_event(event_type: str, data: dict) -> str:
    """Encode one Anthropic-compatible SSE event."""
    return (
        f"event: {event_type}\n"
        f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
    )



async def stream_mock_response(
    model: str,
    delay: float = 0.15,
    text: str = MOCK_RESPONSE,
    tool: str | None = None,
    tool_input: dict = TOOL_INPUT,
) -> AsyncIterator[str]:
    """Generate a deterministic Anthropic Messages SSE stream.

    With `tool`, the stream is one call of that tool with `tool_input`; otherwise it is `text`.
    """
    if tool is None:
        head, dash, tail = text.partition("— ")
        block = {"type": "text", "text": ""}
        deltas = [{"type": "text_delta", "text": fragment} for fragment in (head + dash, tail)]
        stop_reason = "end_turn"
    else:
        block = {"type": "tool_use", "id": f"toolu_mock_{uuid.uuid4().hex[:12]}", "name": tool, "input": {}}
        deltas = [{"type": "input_json_delta", "partial_json": json.dumps(tool_input)}]
        stop_reason = "tool_use"
    message_id = f"msg_mock_{uuid.uuid4().hex[:12]}"

    yield sse_event(
        "message_start",
        {
            "type": "message_start",
            "message": {
                "id": message_id,
                "type": "message",
                "role": "assistant",
                "model": model,
                "content": [],
                "stop_reason": None,
                "stop_sequence": None,
                "usage": {
                    "input_tokens": 10,
                    "output_tokens": 0,
                },
            },
        },
    )

    yield sse_event(
        "content_block_start",
        {
            "type": "content_block_start",
            "index": 0,
            "content_block": block,
        },
    )

    for delta in deltas:
        await asyncio.sleep(delay)

        yield sse_event(
            "content_block_delta",
            {
                "type": "content_block_delta",
                "index": 0,
                "delta": delta,
            },
        )

    yield sse_event(
        "content_block_stop",
        {"type": "content_block_stop", "index": 0},
    )

    yield sse_event(
        "message_delta",
        {
            "type": "message_delta",
            "delta": {
                "stop_reason": stop_reason,
                "stop_sequence": None,
            },
            "usage": {"output_tokens": 8},
        },
    )

    yield sse_event(
        "message_stop",
        {"type": "message_stop"},
    )
