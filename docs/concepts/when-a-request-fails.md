# When a request fails

Most of this lab's code is about saying no: to a missing token, a stale proof, a tool
the user may not call. This page explains how a refusal or a breakdown is reported,
and how to find out what happened from the outside.

## The rule

Every service follows the same rule when a request cannot be served.

1. **Nothing goes onward.** A request that fails a check is not passed to the next
   part. A service that is unsure refuses.
2. **The reply is vague on purpose.** It carries a status code, a fixed short
   message and a request ID. It does not say which check failed, because that would
   help someone probing for a way in.
3. **The log is exact.** One line is written with a precise event name and the same
   request ID. It never contains a token, a key, a prompt or anything the caller
   chose.

So the caller learns that the request failed and gets an ID; the person running the
service uses that ID to find the reason.

```mermaid
flowchart TD
    R["A request arrives"] --> C{"Does every<br/>check pass?"}
    C -->|"yes"| F["Pass it on to<br/>the next part"]
    F --> U{"Did the next<br/>part answer well?"}
    U -->|"yes"| OK["Reply 200<br/>log: invocation_succeeded"]
    U -->|"no: refused, broken<br/>or too slow"| K
    C -->|"no"| K["A known failure:<br/>a status and an event name"]
    K --> KR["Reply: status, fixed message,<br/>request ID"]
    K --> KL["Log: the exact event name,<br/>same request ID"]
    F -.->|"an error nobody<br/>planned for"| X["Reply 500<br/>log: that service's name<br/>for an unplanned error"]
    classDef good fill:#14532d,stroke:#4ade80,color:#fff
    classDef bad fill:#7f1d1d,stroke:#f87171,color:#fff
    classDef odd fill:#3f3f46,stroke:#a1a1aa,color:#fff
    class OK good
    class K,KR,KL bad
    class X odd
```

## What a failed reply looks like

From the model gateway and the broker, a failure that happens before any of the
reply has been sent is a small JSON document, in the same shape the Anthropic
Messages API uses for errors:

```json
{"type": "error",
 "error": {"type": "api_error", "message": "Authorization service unavailable"},
 "request_id": "5f0c…"}
```

The same ID is in the `request-id` header. The matching log line names the cause:

```text
broker event=signer_unavailable broker_request_id=5f0c…
```

The message text depends only on the status code, never on the cause:

| Status | Means | Examples of the event name in the log |
|---|---|---|
| 400 | The request itself is malformed | `invalid_json`, `invalid_query`, `local_boundary_rejected`, `bedrock_request_rejected` |
| 401 | No valid credential, or a new proof is needed | `authentication_failed`, `dpop_nonce_required`, `dpop_rejected`, `session_expired` |
| 403 | The credential is valid but not allowed this | `policy_denied` |
| 413, 415, 431 | Too large, or the wrong kind of content | `body_too_large`, `unsupported_media`, `header_too_large` |
| 429 | The model service is busy or limiting requests (Bedrock backend only) | `bedrock_rejected` |
| 502 | The next part answered badly or not at all | `mock_failed`, `bedrock_failed`, `gateway_failed`, `upstream_failed`, `mcp_gateway_failed`, `invalid_mcp_gateway_response` |
| 503 | Something this service depends on is unavailable | `trust_unavailable`, `replay_unavailable`, `signer_unavailable` |
| 504 | The next part took too long | `mock_timeout`, `bedrock_timeout`, `gateway_timeout`, `upstream_timeout`, `mcp_gateway_timeout` |
| 500 | An error nobody planned for | `invocation_failed`, `request_failed`, `mcp_request_failed`, `exchange_failed` (see Limits) |

A 401 that asks for a new proof is part of normal operation, not a fault: the first
request of a session is answered with a nonce, and the broker repeats it with a
fresh proof. [Tokens and modes](tokens-and-modes.md) explains why.

The other services use the error format of the protocol they speak:

- **The authorization server** answers a refused token request in the OAuth
  format, such as `{"error": "invalid_grant"}`, and logs one `token_exchange` line
  with an event name and a correlation ID.
- **The MCP gateway** answers a problem with the MCP message itself as a JSON-RPC
  error that carries the caller's call ID. Any other refusal is a status code and
  a `request-id` header with an empty body. Its log lines start with `mcp_gateway`.

## Who can fix it

A service only tells a caller about problems the caller can do something about.

The broker stands between Claude Code and the two gateways, and it holds the tokens
and the key. If a gateway refuses the broker's own credential, Claude Code cannot
fix that: it has no token to renew. So the broker does not pass the gateway's 401
or its challenge on. It answers 502, and logs `mcp_gateway_refused_credential` for
a tool request or `invalid_gateway_response` for a model request. None of a
gateway's headers reaches Claude Code.

## A worked example: the signer stops

With `--secure-signer`, the key that signs every proof lives in a separate helper
process. That helper can stop: the screen locks, the helper is killed, or it
refuses a request.

```mermaid
sequenceDiagram
    participant C as Claude Code
    participant B as Broker
    participant S as Signer helper
    participant G as Gateway
    C->>B: A request, with the session secret
    B->>S: Sign a proof for this request
    S--xB: No answer: the helper has stopped
    Note over B: Mark the session as over
    Note over B,G: Nothing is sent to the gateway
    B-->>C: 503, fixed message, request ID
    Note over B: Log: signer_unavailable, same request ID
    C->>B: Another request
    B-->>C: 401
    Note over B: Log: session_expired
    Note over B: The broker stops Claude Code,<br/>says that the helper stopped, and exits with 1
```

Before release 0.5.0 the broker treated signing as something that could not fail.
The request above was answered with a bare 500, and on the model path the log said
`invocation_succeeded`. Two things changed. The broker now reports a signer that
stops, refuses or answers badly as the known failure it is. And on the model path,
in the broker and in the LLM gateway, an unplanned error is logged as
`invocation_failed`, never as a success.

## Finding out what happened

1. Take the `request-id` from the failed reply, or `request_id` from its body.
2. Search that service's output for it. The line's event name is the reason.
3. The broker's lines also carry the gateway's own request ID when the gateway
   answered, so the same request can be followed into the gateway's log.

## A failed tool call and the broker's exit code

A refused tool call is not a failed turn for Claude Code: it hands the refusal to
the model, the model replies in words, and Claude Code reports a success. So the
broker does not rely on that report. It relays every tool call, and it notes
whether each came back as a result without an error. If one did not, the broker
prints `A tool call failed or was refused` and exits with code 1.

## Why the Bedrock adapter refused

`bedrock_rejected` and `bedrock_failed` say that the adapter turned something away,
not what. The adapter writes a line of its own just before the gateway's, with the
same request ID where it has one:

```text
bedrock event=reply_refused reason=tool_call gateway_request_id=5f0c…
gateway event=bedrock_rejected request_id=5f0c…
```

| The adapter's line | What happened |
|---|---|
| `reply_refused reason=…` | Bedrock answered and the adapter refused the answer. The word names the check, below |
| `busy` | The adapter serves one request at a time and was serving another (429) |
| `sdk_error category=… code=…` | The AWS library raised an error: no credentials, access denied, throttling, a timeout. A refusal from Bedrock has the category `ClientError` and its name as the code. The category `UnexpectedError` is everything the adapter has no category for: an ordinary reply that lacks a member, or a connection cut part-way through a reply |
| `worker_not_started` | The gateway process could not start a thread (503) |

The reason is one of twelve words fixed in the code, each for a group of checks in
[`bedrock.py`](../../components/gateway/bedrock.py). Nothing from Bedrock's reply or
from the request is ever in the line.

| Word | The check that refused | Function |
|---|---|---|
| `event_shape` | A stream event is not an object with exactly one member that holds an object | `stream_events` |
| `stream_error` | Bedrock sent an error event in the stream, other than throttling | `stream_events`, `stream_failure` |
| `throttled` | Bedrock sent a throttling event in the stream | `stream_events`, `stream_failure` |
| `event_order` | An event of an unknown kind, one that may not come at that point, a block that starts or stops with the wrong number or starts with nothing said about it, or text with the wrong block number | `stream_events` |
| `role` | The reply is not from the assistant | `stream_events`, `BedrockTransport` |
| `content` | A block or a piece of text does not have the expected members | `output_blocks`, `stream_events` |
| `tool_call` | A tool call has an unexpected member or type, an ID of the wrong form, an input that is not an object, or names a tool that was not offered | `tool_call` |
| `tool_input` | A streamed tool call's input is not one JSON object, or a piece of it has the wrong shape or block number; or an input holds a number that cannot be written, or is nested too deep | `stream_events`, `packed` |
| `stop_reason` | The stop reason is unknown, or disagrees with whether a tool was called | `message`, `stream_events` |
| `usage` | The token counts are not whole numbers from zero up, or are missing from a stream's last event | `usage` |
| `too_large` | The reply, one event of it, or a tool call's kept input is over the size limit | `packed`, `stream_events`, `BedrockTransport` |
| `incomplete` | The stream ended before its stop reason and its token counts arrived | `stream_events` |

A reply refused after the caller has left gets no line; the gateway logs
`client_disconnected`. An ordinary reply that lacks a member the adapter reads
without a check of its own (`output`, `usage`, `stopReason` or `role`) is logged
as `sdk_error` with the category `UnexpectedError`, not with a word.

The AWS library does not hand over an error event in a stream; it raises the error
while the adapter reads. The answer is the same either way: 429 for a throttle,
502 for any other error. That holds while nothing of the reply has been sent. Once
the reply has begun its status is already 200, and an error then cuts it off.

## Limits

- The 503 message reads "Authorization service unavailable" whatever the cause,
  the signer included. The event name is the place to look.
- On the Bedrock backend a request the adapter refuses before it is sent is
  logged as `bedrock_request_rejected`, with no reason: the caller wrote the
  request and can read it. A refusal after that is `bedrock_rejected`, a 503
  included, and one in the middle of a stream is `bedrock_failed`. The adapter
  says why in a line of its own just before; see
  [Why the Bedrock adapter refused](#why-the-bedrock-adapter-refused).
- An unplanned error still produces a plain 500 with no request ID in the reply,
  so it cannot be looked up from the reply. Since release 0.6.0 the five handlers
  that carry a request write one line for it, with the request ID, next to the
  web server's own error output: `invocation_failed` on the model path (LLM
  gateway and broker), `request_failed` in the MCP gateway, `mcp_request_failed`
  on the broker's tool path, and `exchange_failed` at the authorization server's
  token endpoint. The health, metadata and key-list routes and the two mocks
  write no such line, and neither does an error raised while a reply that was
  already logged as a success is being built.
- A reply that fails after part of a stream has been sent ends with an `error`
  event in the stream, without a request ID. A caller that disconnects gets
  nothing.
- The broker does not send a request, model or tool, whose caller has left, and
  gives up the wait for one it already sent; it logs `client_disconnected`. A
  tool call ended this way counts as failed for a fixed-prompt run's exit code.
- `invocation_succeeded` means the whole response was handed to a caller the
  web server still saw as connected. A caller that leaves after the operating
  system has accepted the last piece, or whose departure the web server has
  not yet seen, is logged as a success: the gateway cannot know what was read.
- Two failures were logged under a name that fitted something else until release
  0.6.0. A broken connection from a gateway to the authorization server could be
  logged as `replay_unavailable`; it is now `trust_unavailable`, and keys already
  checked keep serving until their own expiry. A broken connection to the model
  server could be logged as `client_disconnected`; it is now `mock_failed` or
  `bedrock_failed` in the LLM gateway and `gateway_failed` in the broker.
  Neither was ever logged as a success.
- The lab keeps its logs on the terminal each service runs in. Nothing collects or
  retains them.
