# Outcome: bedrock-rejected-reason

Consumes: [spec.md](spec.md)

## What was built

When the Bedrock adapter refuses a reply from Bedrock it writes
`bedrock event=reply_refused reason=<word> gateway_request_id=<id>` before the
gateway's own `bedrock_rejected` or `bedrock_failed` line. The word is one of
twelve fixed in `components/gateway/bedrock.py` (`REASONS`), carried by
`AdapterError` from the check that refused and written by the worker thread. A
request turned away because the adapter is serving another writes `bedrock
event=busy`. The words and what each means are in
[When a request fails](../../../../docs/concepts/when-a-request-fails.md#why-the-bedrock-adapter-refused).

No plan file was written: the change was one unit, built and checked in one go.
No diagram was added: the change is a log line and two tables, not a new idea in
how the parts work together.

## The verifier's findings and the answers

An independent verifier tried to refute the claim of done on 2026-12-10.

1. **Two words could never appear with the real AWS library.** It raises an error
   event in a stream (`EventStreamError`) instead of handing it over, so the
   adapter logged `sdk_error category=UnexpectedError`. The verifier showed this
   with frames it built by hand and the library's own reader, not with a capture
   from Bedrock. Fixed: `stream_failure` gives the raised error the words
   `throttled` and `stream_error`; tests raise the library's own error class.
2. **Thirteen of the 27 places a reply is refused could lose or swap their word
   unnoticed.** Fixed: 17 more stand-in replies, and a test that reads the source
   and fails on any refusal of a reply without a word. Swapping the word at each
   of the 25 places in turn now fails a test every time.
3. **Unwritable tool input in an ordinary reply was logged as `sdk_error`.**
   Fixed: `packed` refuses it with the word `tool_input`. An ordinary reply that
   lacks `output`, `usage`, `stopReason` or `role` still gets `sdk_error`; the spec
   leaves that out, and the page now says so exactly.
4. **Rows of the word table did not match the code** (a tool input that is a list,
   a tool piece with the wrong block number, a block start with no `start`).
   Fixed in the table.
5. **Record items open** (spec status, this record, the roadmap row). Done here.

Held under attack: nothing from the reply, the request or the request-ID header
reaches a log line; no second line for a library error; the adapter's line comes
before the gateway's; no line for a caller who has left; no status, body or check
changed.

## Deliberate mistakes tried

Each was made in `bedrock.py`, a test failed, and the file was restored:

- the "caller has left" condition removed;
- the request ID written without checking its form;
- the `busy` line removed;
- the word at each of the 25 places a reply is refused replaced by another.

## Found on the way, not fixed here

A throttle that Bedrock sends in the middle of a stream is answered with 502, not
429: the library raises it with the code `throttlingException` in lower case, and
`sdk_error` knows only `ThrottlingException`. It was so before this task. Filed on
the backlog.

## Checks

RESULTS
