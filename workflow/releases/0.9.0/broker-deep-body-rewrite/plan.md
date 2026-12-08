# Plan: broker-deep-body-rewrite

Release: 0.9.0 · Roadmap line: `broker-deep-body-rewrite` · A bug fix

Status: **approved** by the owner on 2026-12-07, with the name `invalid_json`. The
reproduction below is narrower than what the verifier later measured; see
[outcome.md](outcome.md). Approval is needed because the
change is on the broker's local side, where Claude Code's requests are judged.

## The bug, reproduced

Claude Code may put one system message among a conversation's messages. The
broker moves it to the `system` field before sending the request on
(`mock_compatible_body` in `components/broker/broker.py`). To do that it reads
the body and writes it again.

A body with such a message and a value nested very deeply is read and then
cannot be written: the JSON writer raises `RecursionError`. Nothing catches it,
so the caller gets a 500 and the log says `invocation_failed`. Nothing is sent
to the gateway.

Reproduced on 2026-12-07 with a body of the form
`{"messages": [system message, user message], "x": [[[...]]]}`:

- Python 3.14.7 on this Mac, calling the function: depths up to 104,583 are
  rewritten; depths 104,584 to 116,205 raise `RecursionError` from the writer;
  from 116,206 the reader itself refuses the body as nested too deeply.
- The same through the broker's own endpoint `/v1/messages` with the test
  client: at depths 105,000, 110,000 and 116,000 the error escapes the handler
  and nothing is sent; at 117,000 the answer is a planned 400.
- Python 3.12 on Linux: no such depth exists. The reader refuses from 9,997,
  before the writer can fail. So the bug is on newer Pythons only.

## Root cause

The write in `mock_compatible_body` expects one kind of failure, a number that
JSON cannot write (`ValueError`), and not the other the same call can raise, a
value nested too deeply for the writer (`RecursionError`). The reader both
gateways share got this fix in release 0.8.0; this write did not.

## The fix

One more `except` clause at that write: `RecursionError` becomes
`Failure(400, "invalid_json")`.

**The one choice in it: which name the refusal gets.**

| Option | For | Against |
| --- | --- | --- |
| `invalid_json` (recommended) | It is what the reader already answers for a body a little deeper, so the caller and the log see one answer for "nested too deeply", wherever it was noticed. No new event name | The body is valid JSON; the name is about what the lab accepts, as it already is for the reader's refusal |
| A new name, such as `body_too_deep` | Says exactly what happened | A second name for the same cause, depending on depth and Python version; one more event to document |
| `unsupported_number`, the clause that is there | No new clause | Wrong: no number is involved |

Nothing else changes: which requests the local boundary accepts, what is sent
to the gateway, headers, the session's secret and the MCP relay are untouched.
A body without an inline system message is still passed on byte for byte and
is never rewritten, at any depth.

## Units

| # | Unit | Check | Status |
| --- | --- | --- | --- |
| 1 | A test that pins the bug: find the first depth that is not rewritten and check it and the depths after it, at the function and through `/v1/messages` (400, `invalid_json` logged, nothing sent) | It fails on the present code on Python 3.14 | **done** |
| 2 | The fix | The test passes; the reproduction no longer raises | **done** |
| 3 | Rule P-INLINE-1 gains the sentence "a body nested too deeply to be written back is refused"; one mutant that removes the new clause | The mutant is caught | **done** |
| 4 | Where else: every other place the broker writes out a value it read | Listed in the record; fixed if small, filed if not | **done** |
| 5 | Broker, gateway and tools suites here and in a `python:3.12-slim` container; linter; docs check | All pass | **done** |
| 6 | Independent verifier, its findings answered; record; roadmap row; pull request | CI, 12 lines; merge on the owner's word | **done** |

## What will not be proven, said in advance

- On Python 3.12 the new test cannot fail, because no depth there is read and
  then fails to be written. It is shown able to fail on 3.14 only, here and in
  CI's 3.14 job.
- No live lab run. Claude Code does not send a body like this, so no lab step
  reaches the changed line, and no accepted protocol behavior changes. Say so
  if you want one anyway.
