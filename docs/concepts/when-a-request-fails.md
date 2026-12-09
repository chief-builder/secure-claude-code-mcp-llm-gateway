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
    Note over B: The broker stops Claude Code and exits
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

## Limits

- The 503 message reads "Authorization service unavailable" whatever the cause,
  the signer included. The event name is the place to look.
- On the Bedrock backend a request the adapter refuses before it is sent is
  logged as `bedrock_request_rejected`. A refusal after that is `bedrock_rejected`,
  a 503 included, and one in the middle of a stream is `bedrock_failed`. Only an
  AWS SDK error or a thread that could not start is explained, by the adapter's
  own line just before: `bedrock event=sdk_error` with a category, or
  `bedrock event=worker_not_started`. A reply from Bedrock that the adapter
  refuses, and a 429 because the adapter is busy, have no reason in the log.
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
