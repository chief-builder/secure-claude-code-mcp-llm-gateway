# Outcome: bedrock-model-not-ready

Status: merged on 2026-12-11 (pull request 102).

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

- Reproduced with the AWS library itself: a real `bedrock-runtime` client was
  handed a 429 reply that names `ModelNotReadyException`, in place of the
  network. The library read the reply and raised the error, and the adapter
  answered 502 for an ordinary request and for a streamed one.
- A new test does that for both kinds of request, with the retry setting the
  real client has, and expects 429, one request sent, and nothing from the
  error's text in the reply. Two older tests gained a case each: the status for
  this name, and the name in the log line. All four cases failed without the fix
  and pass with it.
- Suites on this Mac: mock-llm 27, mock-mcp 33, oauth-lab 143 (23 live skipped),
  oauth-as 262, gateway 640, broker 285 (22 hardware skipped), tools 185; lint and
  docs check pass.
- Both whole lists of deliberate mistakes were rerun, because the lists name
  `bedrock.py`: 252 of 252 and 47 of 47 caught. The first list was run again
  after the verifier pass changed the test: 252 of 252 again. No entry was added. The status of a refusal by
  the model service is not a security check, and the new tests were shown to fail
  without the fix.
- Not run: the three checks with the installed Claude Code (nothing the broker
  asks or a route allows changed) and the Linux container run (no code that
  starts processes changed; CI runs Python 3.12).

## Widened once

- The other eight errors the library lists for the two calls are all on
  `sdk_error`'s list already.
- An error raised while a stream is read goes through `stream_failure`, not
  `sdk_error`. The stream's own list of errors has no "model not ready" member.
  A frame outside that list could still carry the name, as one can carry
  `ThrottlingException`, and would be answered 502; that is filed in the backlog.

## Not verified

No live run. A model that is not ready cannot be asked for from Bedrock, and the
owner runs every AWS command. The refusal is built by the library's `Stubber`
The 429 reply is written by hand from the library's description of the error,
not captured from Bedrock.

## Verifier pass, 2026-12-11

Verdict: holds, with caveats. It sent a real 429 reply through the library and
the whole gateway, with the error named four ways, and got 429 with the
`rate_limit_error` body each time, one request sent, and nothing from the
error's text in a reply or a log line. It compared 756 combinations of error
type and name with `main`: only this name's answer changed. It left no process
running.

| Finding | Answer |
|---|---|
| The new test used the library's `Stubber`, which hands over an error already read: no reply exists, and the library's reading and retrying never run. The test and this record said more than that | Fixed: the test now hands the library a 429 reply to read, with the real client's retry setting, and counts the requests sent. This record was corrected |
| A frame in a stream that is not one of the stream's own members and is named `ModelNotReadyException` is answered 502, where one named `ThrottlingException` is answered 429 | Accepted risk, filed in the backlog as `stream-model-not-ready`: the stream's description has no such member and none has been seen |
| A refusal the library raises is logged with `category=UnexpectedError`, because the library raises a class named after the error, not `ClientError`. So before this task, for every name; the explanation page gives that word another meaning | Filed in the backlog as `sdk-error-category` |
| The roadmap's description of the task still reads as if the bug were open | Left: a task's description says what the task was for, as the 0.12.0 ones did; the row's status says it is done |
