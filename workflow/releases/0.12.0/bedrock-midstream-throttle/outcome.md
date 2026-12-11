# Outcome: bedrock-midstream-throttle

Status: fixed and verified; waiting for the verifier pass and the owner's word to merge.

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
