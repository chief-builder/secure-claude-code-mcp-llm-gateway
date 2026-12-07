# Plan: broker-infinity-rewrite

Release: 0.8.0 · Roadmap line: `broker-infinity-rewrite` · A bug fix · Written 2026-12-07

Plan approval is required: `mock_compatible_body` sits on the broker's local
side.

## The bug

Finding F-5 of [`verify-properties`](../verify-properties/outcome.md). When a
request body has one system message among its messages, the broker moves it to
the `system` field and writes the whole body out again. A number too large for
a float, such as `1e999`, is read as infinity and written back as `Infinity`,
which is not JSON. The gateway refuses that body with a 400. So the broker
sends the gateway a body it knows how to refuse, and the log names the gateway's
refusal, not the cause.

Claude Code does not send such numbers. Only a local caller that writes one
gets here.

## The change

One place, `mock_compatible_body` in `components/broker/broker.py`: ask the
JSON writer to refuse a number that is not finite (`allow_nan=False`), and turn
its refusal into `Failure(400, "unsupported_number")`. The broker answers 400
itself, writes one audit line with that event name and the request ID, and
sends nothing to the gateway.

What the caller sees does not change: a 400 before, a 400 after. What changes
is who refuses, and that the log says why.

## What stays as it is

- A body with no inline system message is still passed on byte for byte, large
  number included, and the gateway still accepts it. So the same number is
  refused with an inline system message and accepted without one. That
  difference exists today.
- Removing it means refusing such numbers in the reader both gateways share,
  which changes what the gateways accept. Not in this task.

## The choice not taken

Writing the number back as it came (`1e999`). Python's JSON writer cannot do
that; it would need a second reader that keeps each number's text and a writer
of our own. That is a lot of code on the broker's local side for a number
nothing useful sends.

## How it will be shown

- The two tests marked as expected to fail become ordinary tests. The property
  test passes as written: rule P-INLINE-1 already allows a refusal. The second
  test is rewritten to expect the 400 with the new event name.
- One test through the broker's `/v1/messages` route: the answer is 400, the
  audit line is `unsupported_number`, and the gateway was not called.
- A mutant that removes the refusal must fail a test.
- Gateway and broker suites on this Mac and on Linux with Python 3.12; lint and
  the documentation check.
- An independent verifier pass, answered in the task's record.
- No live lab run: only a body with a number that is not finite behaves
  differently, and the lab's flow sends none.
