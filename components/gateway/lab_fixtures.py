"""Synthetic responses shared by the gateway tests and the offline Claude Code check."""

import json

import httpx

import bedrock

MOCK_SECRET = "synthetic_mock_secret_canary"


class Bytes(httpx.AsyncByteStream):
    def __init__(self, *chunks):
        self.chunks = chunks
        self.closed = False

    async def __aiter__(self):
        for chunk in self.chunks:
            yield chunk

    async def aclose(self):
        self.closed = True


def reply(data):
    return httpx.Response(200, stream=Bytes(json.dumps(data).encode()),
                          headers={"content-type": "application/json"})


def routes(tool_use=False, max_output_tokens=128):
    return {"lab-claude-text": {
        "region": "us-east-1", "model_id": "synthetic.claude",
        "resource_arns": ["arn:aws:bedrock:us-east-1::foundation-model/synthetic.claude"],
        "capabilities": sorted(bedrock.REQUIRED_CAPABILITIES) + ["tool_use"] * tool_use,
        "max_output_tokens": max_output_tokens,
        "allowed_parameters": ["max_tokens", "stop_sequences", "temperature", "top_p"],
        "route_version": "lab-route-1",
    }}


def events():
    return [
        {"messageStart": {"role": "assistant"}},
        {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"text": "MOCK"}}},
        {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"text": "_OK"}}},
        {"contentBlockStop": {"contentBlockIndex": 0}},
        {"messageStop": {"stopReason": "end_turn"}},
        {"metadata": {"usage": {"inputTokens": 10, "outputTokens": 8}}},
    ]


class Stream:
    def __init__(self, values):
        self.values = values
        self.closed = False

    def __iter__(self):
        yield from self.values

    def close(self):
        self.closed = True


def tool_events(name="mcp__lab__lab_echo", pieces=('{"text": "MOCK', '_TOOL_CALL"}')):
    """A streamed reply in which the model says a few words and then calls one tool."""
    return [
        {"messageStart": {"role": "assistant"}},
        {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"text": "Calling."}}},
        {"contentBlockStop": {"contentBlockIndex": 0}},
        {"contentBlockStart": {"contentBlockIndex": 1,
                               "start": {"toolUse": {"toolUseId": "tooluse_synthetic-1", "name": name,
                                                     "type": "tool_use"}}}},
        *({"contentBlockDelta": {"contentBlockIndex": 1, "delta": {"toolUse": {"input": piece}}}}
          for piece in pieces),
        {"contentBlockStop": {"contentBlockIndex": 1}},
        {"messageStop": {"stopReason": "tool_use"}},
        {"metadata": {"usage": {"inputTokens": 10, "outputTokens": 8}}},
    ]


class Client:
    def __init__(self, values=None, failure=None, content=None, stop="end_turn"):
        self.calls = []
        self.closed = False
        self.events = Stream(events() if values is None else values)
        self.failure = failure
        self.content = [{"text": "MOCK_OK"}] if content is None else content
        self.stop = stop

    def converse(self, **args):
        self.calls.append(args)
        if self.failure:
            raise self.failure
        return {"output": {"message": {"role": "assistant", "content": self.content}},
                "stopReason": self.stop, "usage": {"inputTokens": 10, "outputTokens": 8},
                "ResponseMetadata": {"RequestId": "synthetic-aws-id"}}

    def converse_stream(self, **args):
        self.calls.append(args)
        if self.failure:
            raise self.failure
        return {"stream": self.events, "ResponseMetadata": {"RequestId": "synthetic-aws-id"}}

    def close(self):
        self.closed = True
