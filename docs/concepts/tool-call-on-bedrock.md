# A tool call through the Bedrock adapter

A model cannot call a tool; it can only ask for one in its reply
([how a tool call works](claude-code-to-tool-server.md#how-a-tool-call-works)).
Claude Code speaks the Anthropic Messages form. Amazon Bedrock's Converse
interface carries the same ideas under other names. This page shows what the
gateway's Bedrock adapter, [`bedrock.py`](../../components/gateway/bedrock.py),
changes on the way there and back, and what it refuses. Unfamiliar terms are in
the [glossary](../glossary.md).

Tool use is off unless the route asks for it: the route's `capabilities` must
list `tool_use`. On any other route a request that offers a tool gets a 400, as
it did before release 0.9.0.

It is proven with the real Claude Code and a stand-in for Bedrock, and by a live
run on 2026-12-07 in which Claude Haiku 4.5 on Bedrock chose and called a tool
([record](../../workflow/releases/0.9.0/real-model-tool-call/outcome.md)).

A reply of text only, and what happens when Bedrock goes quiet or refuses, is in
[a streamed text reply from Bedrock](bedrock-text-stream.md).

## The three trips

```mermaid
sequenceDiagram
    participant C as Claude Code
    participant A as Model gateway with the Bedrock adapter
    participant B as Bedrock
    participant T as Tool server, through the broker and the MCP gateway

    C->>A: Request 1: the prompt and the tools
    Note over A: Leaves out tools marked as deferred.<br/>Refuses anything it does not understand: 400
    A->>B: Converse request with toolConfig
    B-->>A: Reply: toolUse, stop reason tool_use
    Note over A: The call must name a tool that was sent.<br/>Its input must be one JSON object. Otherwise: 502
    A-->>C: Reply: tool_use, stop reason tool_use
    C->>T: tools/call
    T-->>C: The result
    C->>A: Request 2: the same, plus the call and its result
    A->>B: Converse request with toolUse and toolResult
    B-->>A: Reply: text
    A-->>C: Reply: text
```

The adapter never talks to the tool server. It carries the model's request for a
call one way and the result the other way. Whether the user may call the tool is
decided by the [MCP gateway](mcp-gateway.md).

## What changes its name

```mermaid
flowchart LR
    subgraph M["Anthropic Messages, from and to Claude Code"]
        M1["tools: name, description, input_schema"]
        M2["tool_use: id, name, input"]
        M3["tool_result: tool_use_id, content, is_error"]
        M4["stop_reason: tool_use"]
    end
    subgraph V["Bedrock Converse"]
        V1["toolConfig.tools: toolSpec with name,<br/>description, inputSchema.json"]
        V2["toolUse: toolUseId, name, input"]
        V3["toolResult: toolUseId, content as text,<br/>status success or error"]
        V4["stopReason: tool_use"]
    end
    M1 --> V1
    M2 <--> V2
    M3 --> V3
    V4 --> M4
```

Nothing is added. The name, the description, the schema, the ID of a call, its
input and a result's text arrive as they were sent.

## A streamed call is held until it is whole

Bedrock streams a call's input as pieces of JSON text. The adapter keeps the
pieces until the block ends and sends them on as one piece, once they read as
one JSON object.

```mermaid
sequenceDiagram
    participant B as Bedrock
    participant A as Adapter
    participant C as Claude Code

    B->>A: contentBlockStart: toolUse with an ID and a name
    A->>C: content_block_start: tool_use, empty input
    B->>A: contentBlockDelta: {"text": "MOCK
    B->>A: contentBlockDelta: _TOOL_CALL"}
    Note over A: Keeps both pieces
    B->>A: contentBlockStop
    Note over A: Reads the pieces as one JSON object.<br/>If they are not one, the stream is broken off
    A->>C: content_block_delta: input_json_delta with the whole object
    A->>C: content_block_stop
```

A call is passed on only when the model stopped to wait for it, with the stop
reason `tool_use`. A call cut off by the limit on a reply's output tokens comes with
the stop reason `max_tokens`, so the reply is refused and Claude Code never
acts on half a call. While pieces are kept nothing is sent, so the adapter also
watches for a caller who has left, and it keeps at most 1 MB for one call.

## What is refused

| In a request, with a 400 | In a reply from Bedrock, with a 502 or a broken stream |
|---|---|
| Any tool field on a route without `tool_use` | A call when the request sent no tools |
| More than 16 tools, two with one name, or a name that is not 1 to 64 letters, digits, `_` or `-` | A call to a tool that was not sent |
| A tool with a field other than `name`, `description`, `input_schema` and `defer_loading`, which covers the tools the Anthropic API defines itself and asks for by a `type` | A name of the wrong form, or an ID that is not 1 to 64 letters, digits, `_`, `-`, `.` or `:` |
| A schema whose type is not `object` | Input that is not one JSON object |
| `tool_choice` other than `{"type": "auto"}` | The stop reason `tool_use` with no call, or a call with any other stop reason |
| | A call with a member other than its ID, name and input. One exception, seen in the live run: Bedrock marks a call with `type` set to `tool_use`, which is accepted and not passed on; any other `type` is refused |
| A call or a result when no tool is sent on, a call that names a tool not sent on, a call outside an assistant message, a result outside a user message | Any block that is neither text nor a call |
| A result that is empty or not text | A stop reason the adapter does not know, `malformed_tool_use` among them |
| A number too large to send on, such as `1e999`, in a schema or a call's input | More than 1 MB kept for one call |

Two things are left to Bedrock: whether each result answers a call in the
message before it, and whether a call's input fits the tool's schema. The tool
server and the MCP gateway judge the call itself.

A tool marked `"defer_loading": true` is left out and not refused. On the
Anthropic API such a tool is hidden from the model until it is searched for.
Converse has no such idea, and Claude Code sends one such entry with every
request, so the adapter hides it for good.
