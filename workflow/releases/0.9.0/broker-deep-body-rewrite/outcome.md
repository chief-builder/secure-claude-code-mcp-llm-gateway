# Outcome: broker-deep-body-rewrite

Release: 0.9.0 · Roadmap line: `broker-deep-body-rewrite` · A bug fix

Plan: [plan.md](plan.md), approved by the owner on 2026-12-07 with the refusal
named `invalid_json`.

## The bug and its cause

A request body with an inline system message and a value nested very deeply was
read by the broker and could not be written back when the broker moved the
message to `system`. The JSON writer raised `RecursionError`, nothing caught it,
and the caller got a 500 logged as `invocation_failed`. Nothing was sent to the
gateway. The write in `mock_compatible_body`, `components/broker/broker.py`,
expected only a number JSON cannot write, not a value too deep for the writer.

The plan's reproduction used nested lists on one Python. The verifier measured
more, and the picture is wider than the plan said: whether a body can be read
and not written depends on the Python build and on what is nested.

| Python build | Lists: depths read and not written | Objects `{"a":{"a":...}}` |
| --- | --- | --- |
| 3.14.7, Homebrew, this project's environment on this Mac | 11,622 (from 104,584) | 54,682 (from 61,513) |
| 3.14.7, managed by uv, what a fresh clone gets on this Mac | none | 18,592 |
| 3.14.3, managed by uv, Linux container | 12,429 | 30,447 |
| 3.12, Linux container | none | none |

## The fix

One more `except` clause at that write: `RecursionError` becomes a 400 logged
as `invalid_json`, the reader's own answer for a body nested a little deeper.
Nothing else on the broker's local side changed. The verifier compared `main`'s
function with this one on 3,000 generated bodies: they differ on 6, and those
are exactly the error becoming the refusal.

## How it was shown

- Two tests, each for nested lists and nested objects. One calls the function;
  one goes through `/v1/messages` and checks that a refused body sends nothing
  and that a body sent on has lost its inline system message. Each finds the
  first depth that is not rewritten and checks it and the next 39.
- Shown able to fail: on `main`'s broker both tests fail on both Python 3.14.7
  builds on this Mac (for objects on both, for lists on the Homebrew one). The
  mutant `M-INLINE-1e`, the code before the fix, is caught on both builds.
- On Python 3.12 the tests cannot fail and the mutant survives, as the plan
  said in advance: no such body exists there.
- An endpoint scan of every depth around both limits, with and without an
  inline system message: only planned outcomes. The verifier repeated it for 11
  shapes, through a real web server for five of them.
- Suites, all offline. This Mac (Python 3.14): gateway 576 passed; broker 161
  passed and 15 skipped (hardware signer); tools 185 passed; the linter passes.
  Linux (Python 3.12): gateway 575 passed and 1 skipped; broker 161 passed and
  15 skipped; tools 185 passed (run before the tests were reworked).
- No live lab run, as the plan said: Claude Code sends no such body.

## Where else

- The broker writes out a caller's value in this one place. Its MCP relay passes
  the body on unread, and its other JSON code only reads.
- **The previous task's tests had the same blind spot.** The two tests added for
  `mcp-reply-write-failure` nested only lists, so on the uv-managed 3.14.7 build
  they passed on the code from before that fix. They now nest objects too, and
  fail on that code on both builds. The test for a caller's arguments also uses
  a stand-in tool server now: with the real mock server, a request the gateway
  rightly sent on could be refused by the tool server itself, which the gateway
  rightly reports as a bad reply, and the test took for a failure.

## The independent verifier

Verdict: "holds with caveats". It could not make any body escape the handler or
reach the gateway after a refusal. It found no depth where the broker's second
read fails after the first passed, and no sibling in the broker's other paths.

| # | Finding | Answer |
| --- | --- | --- |
| 1 | On the uv-managed Python 3.14.7 both new tests passed on unfixed code and the mutant survived, although the bug exists there for nested objects | Fixed: the tests nest objects as well as lists. Shown to fail on unfixed code on that build, and the mutant is caught there |
| 2 | "Python 3.14 has such depths and 3.12 does not" treats a property of build and shape as one of version | The rule, the mutant's comment and this record say build and shape. The plan is left as approved; the table above corrects it |
| 3 | The endpoint test alone would not notice a fix that caught the error and sent the body on unchanged | The stand-in gateway now refuses a body that still has an inline system message |

Not shown: that CI's Python 3.14 job is a build on which the tests can fail. It
is a different machine type from every build measured here. Objects had such
depths on all three 3.14 builds measured, which is the reason to expect it.

## Decided on the owner's behalf

- The reworked tests of the previous task ride in this pull request rather than
  one of their own.
