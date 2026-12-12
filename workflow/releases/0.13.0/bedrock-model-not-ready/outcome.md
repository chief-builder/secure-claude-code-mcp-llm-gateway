# Outcome: bedrock-model-not-ready

Status: in review

A bug fix small enough that this page is its whole record: the problem, the
cause, the fix and the proof.

## The problem

Bedrock can refuse a request because the model is not ready to serve it yet. The
service sends that refusal with status 429, "try again shortly", under the name
`ModelNotReadyException`. The gateway answered 502, "the model service failed".
A caller that waits and retries on 429 gave up instead.

## Root cause

`sdk_error` in `components/gateway/bedrock.py` turns an error the AWS library
raises into the gateway's answer by the error's name, and answers 502 for a name
it does not know. Its list of names was written by hand, and
`ModelNotReadyException` was never on it. The library's own description of the
two calls the adapter makes (`Converse` and `ConverseStream`) lists nine errors;
this was the only one missing.

## The fix

In `sdk_error`: `ModelNotReadyException` is answered with 429, as a throttle is,
and the log line names it where it said `Unclassified`. Two words in one
function.

## How it was proven

All on 2026-12-11, offline.

- Reproduced with the AWS library itself: a real `bedrock-runtime` client whose
  HTTP reply is a stand-in (the library's `Stubber`) raised the refusal as the
  library does, and the adapter answered 502 for an ordinary request and for a
  streamed one.
- A new test does that for both kinds of request and expects 429, with nothing
  from the error's text in the reply. Two older tests gained a case each: the
  status for this name, and the name in the log line. All four cases failed
  without the fix and pass with it.
- Suites on this Mac: mock-llm 27, mock-mcp 33, oauth-lab 143 (23 live skipped),
  oauth-as 262, gateway 640, broker 285 (22 hardware skipped), tools 185; lint and
  docs check pass.
- Both whole lists of deliberate mistakes were rerun, because the lists name
  `bedrock.py`: 252 of 252 and 47 of 47 caught. No entry was added. The status of a refusal by
  the model service is not a security check, and the new tests were shown to fail
  without the fix.
- Not run: the three checks with the installed Claude Code (nothing the broker
  asks or a route allows changed) and the Linux container run (no code that
  starts processes changed; CI runs Python 3.12).

## Widened once

- The other eight errors the library lists for the two calls are all on
  `sdk_error`'s list already.
- An error raised while a stream is read goes through `stream_failure`, not
  `sdk_error`. The stream's own list of errors has no "model not ready" member,
  so nothing changes there.

## Not verified

No live run. A model that is not ready cannot be asked for from Bedrock, and the
owner runs every AWS command. The refusal is built by the library's `Stubber`
from the name and the status, not captured from Bedrock.
