# A streamed text reply from Bedrock

Claude Code asks for a reply in pieces, in the form of the
[Anthropic Messages API](../glossary.md#anthropic-messages-api). Amazon Bedrock
streams in a form of its own, the
[Converse](../glossary.md#bedrock-converse) stream. This page shows how the
model gateway's Bedrock adapter turns one into the other for a text reply, why
it serves one request at a time, how it names the stop sequence that matched,
and what the caller sees when Bedrock goes quiet or refuses in the middle.

A streamed tool call is on [its own page](tool-call-on-bedrock.md). Everything
here is in [`bedrock.py`](../../components/gateway/bedrock.py).

## The path of one reply

The gateway has already checked the token, the proof and the policy when the
adapter is asked. The adapter checks the request, takes its one lock, and
starts a worker thread that calls Bedrock. The worker hands finished pieces
back through a queue that holds two.

```mermaid
sequenceDiagram
    participant C as Claude Code, through the broker
    participant G as Model gateway
    participant A as Bedrock adapter
    participant W as Worker thread
    participant B as Amazon Bedrock
    C->>G: request, stream: true
    G->>A: prepare: refuse what the route does not allow
    Note over G: only now is the proof recorded
    G->>A: send
    A->>A: take the lock, or answer 429 at once
    A->>W: start
    W->>B: converse_stream
    loop each event
        B-->>W: an event
        W-->>A: a finished piece, into a queue of two
        A-->>G: the piece
        G-->>C: the piece
    end
    W->>W: close the stream, free the lock
```

The queue is small on purpose: a caller who reads slowly makes the worker wait,
and the worker then stops reading from Bedrock, so the gateway never holds more
than a few pieces of someone's reply.

## One request at a time, for everyone

The adapter has one lock (`capacity` in `BedrockTransport`). A request that
finds it taken does not wait: it is answered with status 429 at once, and the
adapter logs `bedrock event=busy`. The lock is freed only when the worker has
closed Bedrock's stream, so a caller who leaves does not free it early.

This is a limit of the lab, not a feature: one person's long reply keeps every
other user out until it ends
([limitation](../limitations.md#what-the-lab-does-not-do)).

## Bedrock's events, and what is sent for each

| Bedrock sends | The adapter sends | Held back? |
|---|---|---|
| `messageStart` | `message_start`, with the route's name as the model and token counts of zero | no |
| `contentBlockStart`, or the first piece of text | `content_block_start` | no |
| `contentBlockDelta` with text | `content_block_delta`, one for one | no |
| `contentBlockStop` | `content_block_stop` | no |
| `messageStop`, with the reason the reply ended | nothing yet | yes, until the counts arrive |
| `metadata`, with the token counts | `message_delta`, with the stop reason, the stop sequence and the counts | |
| the end of the stream | `message_stop`, only if a start, a stop and the counts were all seen | |

Text is passed on as it comes. The only thing the adapter keeps for a moment is
the reason the reply ended, because the Messages form puts the reason and the
token counts in one event and Bedrock sends them in two.

The adapter accepts these events in this order only. A reply in another order,
one with a stop reason it does not know, or one over 1 MB in all is cut off
with an error, and the adapter logs `bedrock event=reply_refused` with the
reason. A reply that ends without its last events gets no `message_stop`, so
Claude Code never takes a cut-off reply for a whole one.

## Naming the stop sequence that matched

A request may give up to four [stop sequences](../glossary.md#stop-sequence):
texts that end the reply when the model writes one. Claude Code expects to be
told which one matched. Bedrock's stream says only that one did.

```mermaid
flowchart TD
    S["The reply ended with<br/>stop reason stop_sequence"] --> Q1{"Did Bedrock name<br/>the sequence?"}
    Q1 -- "yes, and it was one<br/>the request gave" --> N1["Pass that name on"]
    Q1 -- "yes, but not one<br/>the request gave" --> N3
    Q1 -- no --> Q2{"Did the request give<br/>exactly one?"}
    Q2 -- yes --> N2["It can only be that one:<br/>name it"]
    Q2 -- "no, several" --> N3["stop_sequence is null"]
    classDef good fill:#14532d,stroke:#4ade80,color:#fff
    classDef bad fill:#7c2d12,stroke:#fb923c,color:#fff
    class N1,N2 good
    class N3 bad
```

The adapter does not hold text back to work out the answer itself. With several
stop sequences a streamed reply therefore has the stop reason `stop_sequence`
and no name ([limitation](../limitations.md#what-the-lab-does-not-do)). The
function is `matched_stop`.

## When Bedrock goes quiet, refuses or is cut off

What the gateway's caller sees depends on whether the reply has begun, because
a status can be sent only once. The caller is the broker, and the broker does
not pass a refusal's status on: for any of them Claude Code shows "API Error:
502", or 504 when the broker itself gave up waiting
([messages and what to do](../messages.md#what-claude-code-shows-is-the-brokers-answer)).

| What happens | Before the reply has begun | After it has begun |
|---|---|---|
| Bedrock is busy (a throttle) | Status 429 | The adapter cuts the reply off |
| The model is not ready | Status 429 | |
| Bedrock refuses the gateway's access, or is unavailable | Status 503 | |
| The model timed out, or Bedrock sends nothing for 15 seconds | Status 504 | The reply ends with an error |
| Any other error from Bedrock, or a reply the adapter refuses | Status 502 | The adapter cuts the reply off |
| The whole request passes the gateway's 60 seconds | Status 504 | The reply ends with an error |
| The adapter is serving someone else | Status 429, at once | |

A reply that is cut off after it has begun ends with an error event in place
of `message_stop`: the gateway writes it, since the status was already sent.

The adapter makes one attempt and so does the broker. The 15-second silence was
seen live, twice, with one model on a request for a long text: Claude Code
showed "API Error: 504" and tried once more by itself
([limitation](../limitations.md#what-the-lab-does-not-do)). The broker waits 15
seconds for the gateway as well, so in that case either of them may be the one
that gives up first.

How sure each cell is: the statuses before a reply has begun are tested, and so
is the adapter cutting a reply off at a throttle. The error event after a
silence, and the 60 seconds with Bedrock behind the gateway, are read from the
code; the 60 seconds are tested with the mock model only.

The gateway's log names what happened, with an event such as
`bedrock_rejected`, `bedrock_failed` or `bedrock_timeout`, and the adapter's
own line next to it gives the reason. No log line holds any of the reply
([when a request fails](when-a-request-fails.md)).

## When the caller leaves

The gateway notices a caller who has gone and closes the reply. The worker
looks for that after each event from Bedrock arrives and while it waits on a
full queue. It then closes Bedrock's stream and frees the lock, and the gateway
logs `client_disconnected`. A caller who leaves while Bedrock is silent frees
the lock only at the next event, or after the 15 seconds.

## What is refused before Bedrock is called

The adapter checks a request twice against the one
[Bedrock route](../glossary.md#bedrock-route) before any call is made, and
answers status 400 for:

- an image, or any part of a message that is not plain text. A tool call and a
  tool's result are allowed only when the request offers tools, on a route that
  lists `tool_use` ([a tool call](tool-call-on-bedrock.md#what-is-refused));
- thinking turned on, or a field the adapter does not know;
- `max_tokens` missing or above the route's limit, which is at most 10,000;
- more than four stop sequences.

The proof is recorded only after these checks, so a request refused here does
not use one up.

## Where it is tested

All in [`test_bedrock.py`](../../components/gateway/tests/test_bedrock.py)
unless another file is named.

| What | Test |
|---|---|
| The pieces of an ordinary reply, in order | `test_json_and_incremental_sse` |
| A reply out of order gets no `message_stop` | `test_invalid_stream_has_no_success_terminal` |
| A second request while one is served | `test_a_request_turned_away_because_the_adapter_is_busy_is_logged` |
| The lock is kept until the worker has finished | `test_cancel_keeps_capacity_until_worker_finishes` |
| A slow reader makes the worker wait | `test_slow_consumer_bounds_provider_reads` |
| The matched stop sequence | `test_matched_stop_sequence`, `test_the_whole_adapter_names_the_matched_stop_sequence` |
| A throttle after the reply has begun | `test_a_throttle_after_the_reply_has_begun_cuts_it_off` |
| A model that is not ready | `test_model_not_ready_from_the_library_is_answered_429` |
| One attempt only | `test_errors_and_single_attempt` |
| An image, thinking or too high a `max_tokens` refused before the call | `test_rejects_before_sdk` |

The order of events between the gateway, the worker and a caller who leaves is
also [tried in every order on a model](model-checking.md) (`Bedrock.tla`).

Not tested: a Bedrock stream that goes quiet for 15 seconds, which was only
seen live; a request with more than four stop sequences; and the gateway's
`client_disconnected` line for a caller who leaves during a text reply.
