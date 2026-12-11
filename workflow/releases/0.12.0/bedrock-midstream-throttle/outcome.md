# Outcome: bedrock-midstream-throttle

Status: fixed and verified; waiting for the owner's word to merge the pull request.

A bug fix small enough that this page is its whole record: the problem, the
cause, the fix and the proof.

## The problem

When Bedrock is limiting requests it can say so as the first message of a
streamed reply. The gateway then answered 502, "the model service failed",
where it answers 429, "slow down", for every other form of the same news. A
caller that waits and retries on 429 gave up instead.

## Root cause

The adapter meets an error message in a stream in two forms. In a list of
events it is a member, and `stream_events` in `components/gateway/bedrock.py`
answers a throttle with 429. The AWS library never hands it over as a member:
it raises `EventStreamError` while the adapter reads. `stream_failure`, which
handles the raised form, was written to keep the 502 that such an error had
before it was given a name in the log. So the one form that happens with the
real library got the other answer.

## The fix

In `stream_failure`: a raised throttle is answered with 429, any other raised
error with 502, the same as the member form. A throttle is known by the stream's
own name for it, `throttlingException`, or by the name the service uses
everywhere else, `ThrottlingException`; the second was added after the verifier
pass.

What does not change: once a piece of the reply has been sent, its status is
already 200, and an error after that cuts the reply off. The task's name says
"midstream"; the status can only differ for an error that arrives before
anything was sent.

## How it was proven

All on 2026-12-11, offline.

- Reproduced with the AWS library itself: a throttle message built by hand from
  the library's description of the stream, read by the library's own stream reader, raised
  `EventStreamError` with the code `throttlingException`, and the adapter
  answered 502.
- A new test does the same through the whole adapter for four error names and
  compares each answer with the answer to the same error as a list member. It
  failed for the throttle before the fix (502 against 429) and passes after. A
  second test shows a throttle after the reply has begun still cuts it off.
- The older test of this path replaced the library's stream with a stand-in
  that sent two events first, so its reply was always cut off and its status
  never looked at.

- Suites on this Mac: mock-llm 27, mock-mcp 33, oauth-lab 143 (23 live skipped),
  oauth-as 262, gateway 637, broker 284 (22 hardware skipped), tools 185; lint and
  docs check pass. All but the gateway's ran one commit before the last, which
  changed one condition in `bedrock.py` and its tests.
- Both whole lists of deliberate mistakes were rerun on the last commit, because
  the lists name `bedrock.py`: 252 of 252 and 47 of 47 caught. No entry was added.
  The status of a throttle is not a security check, and the new test was shown to
  fail without the fix.
- Not run: the three checks with the installed Claude Code (nothing the broker
  asks or a route allows changed) and the Linux container run (no code that
  starts processes changed; CI runs Python 3.12).

## Widened once

- A throttle on an ordinary, not streamed, request, and one refused before the
  stream opens, are raised as `ClientError` with `ThrottlingException` and were
  already answered with 429 by `sdk_error`.
- Other errors raised in a stream (`serviceUnavailableException`,
  `internalServerException` and so on) are answered with 502 in both forms. Before
  a stream opens the same conditions get 503 and 504. Left as it is: both forms
  agree, which is what this task is about, and none has been seen live.

## Not verified

No live run. A throttle cannot be asked for from Bedrock, and the owner runs
every AWS command. The frames are built from the library's own description of
the stream, not captured from Bedrock.

## Verifier pass, 2026-12-11

Verdict: holds, with caveats. It read the frames with the real library through
the whole adapter and through the gateway, found no wrong 429 and nothing from
the error's text in a reply or a log line, and left no process running.

| Finding | Answer |
|---|---|
| The 429 hangs on one exact spelling. An error frame that is not one of the stream's own members can carry `ThrottlingException`, and was answered 502 | Fixed: both names are a throttle. Tests for four frame forms, among them the capitalised name as an exception type, for which the library reports no code and the answer stays 502 |
| No committed test showed the gateway handing this 429 to its caller | Fixed: the gateway-level test now sends such a frame and checks the status and the `rate_limit_error` body |
| The record named `modelTimeoutException`, which is not a member of this stream | Corrected |
| "Byte for byte as Bedrock frames it" said more than was shown | Corrected: built from the library's description, not captured |
| `ModelNotReadyException` before a stream opens is answered 502 where the service says 429; so before this task | Filed in the backlog as `bedrock-model-not-ready` |
| The record did not say the lists of deliberate mistakes were rerun | They were, after the pass; results above |

## Lesson

Captured as a pitfall in `workflow/PROJECT.md`: this Mac has no `timeout`
command, and a command wrapped in one fails without running. The first whole
run of the suites in this task did nothing for that reason.
