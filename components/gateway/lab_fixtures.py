"""Synthetic responses shared by the gateway tests and the offline Claude Code check."""

import base64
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


def github_refuses_token():
    """What GitHub's server answered a made-up token on 2026-12-18."""
    return httpx.Response(401, stream=Bytes(b"unauthorized: token authentication failed\n"),
                          headers={"content-type": "text/plain; charset=utf-8"})


def github_misses_header(request, sent):
    """GitHub's refusal of a call whose `owner` or `repo` is not repeated as a header, or None.

    The real server answered so on 2026-12-18. A value that is not plain text is
    expected in the protocol's Base64 form.
    """
    for name in ("owner", "repo"):
        value = sent["params"].get("arguments", {}).get(name) if sent["method"] == "tools/call" else None
        if not isinstance(value, str):
            continue
        plain = value.isascii() and value.isprintable() and value == value.strip() and value != "" \
            and not (value.startswith("=?base64?") and value.endswith("?="))
        expected = value if plain else "=?base64?" + base64.b64encode(value.encode()).decode() + "?="
        if request.headers.get(f"mcp-param-{name}") != expected:
            message = f'header mismatch: missing Mcp-Param-{name} header for parameter "{name}"'
            return httpx.Response(400, stream=Bytes(json.dumps(
                {"jsonrpc": "2.0", "id": 1, "error": {"code": -32020, "message": message}}).encode()),
                headers={"content-type": "application/json"})
    return None


class GitHubStandIn:
    """GitHub's tool server as far as the offline checks need it. It never reaches the internet.

    It knows the tokens it is given, answers in GitHub's form, an event stream of one
    event, and keeps every request it gets in `requests`.
    """

    TOOLS = ("get_file_contents", "search_repositories", "list_commits", "get_me")
    FILE_TEXT = "Hello World!"

    def __init__(self, tokens):
        self.tokens, self.requests = frozenset(tokens), []

    def __call__(self, request):
        self.requests.append(request)
        if request.headers.get("authorization", "").removeprefix("Bearer ") not in self.tokens:
            return github_refuses_token()
        sent = json.loads(request.content)
        if github_misses_header(request, sent):
            return github_misses_header(request, sent)
        if sent["method"] == "tools/list":
            result = {"resultType": "complete", "tools": [
                {"name": name, "description": "A stand-in for one of GitHub's tools.",
                 "inputSchema": {"type": "object", "properties": {
                     "owner": {"type": "string"}, "repo": {"type": "string"}, "path": {"type": "string"}}}}
                for name in self.TOOLS]}
        else:
            result = {"resultType": "complete", "isError": False,
                      "content": [{"type": "text", "text": self.FILE_TEXT}]}
        data = json.dumps({"jsonrpc": "2.0", "id": 1, "result": result}).encode()
        return httpx.Response(200, stream=Bytes(b"event: message\ndata: " + data + b"\n\n"),
                              headers={"content-type": "text/event-stream"})
