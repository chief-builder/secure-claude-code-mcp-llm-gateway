# Outcome: broker-infinity-rewrite

Release: 0.8.0 · Roadmap line: `broker-infinity-rewrite` · A bug fix · Written 2026-12-07

Plan: [plan.md](plan.md), approved by the owner on 2026-12-07.

## The bug

Finding F-5 of [`verify-properties`](../verify-properties/outcome.md). When a
request body has one system message among its messages, the broker moves it to
the `system` field and writes the body out again. A number too large for a
float, such as `1e999`, is read as infinity and was written back as `Infinity`,
which is not JSON. The gateway refused that body with a 400.

## The fix

`mock_compatible_body` in `components/broker/broker.py` asks the JSON writer to
refuse a number that is not finite and turns the refusal into
`Failure(400, "unsupported_number")`. The broker answers 400, writes one audit
line with the event name and request ID, and sends nothing to the gateway.

The caller got a 400 before and gets one now. What changed is who refuses and
that the log says why.

No change to token validation, DPoP, replay protection or key handling. The
function is on the broker's local side, which is why the plan was approved
first.

## What stays as it was

- A body with no inline system message is passed on byte for byte, such a
  number included, and the gateway accepts it.
- A number of that kind inside the inline system message itself, in a field
  the broker drops, does not stop the rewrite: it is not written back.

## How it was shown

- The two tests marked as expected to fail are ordinary tests. The property
  test now expects a refusal exactly when the body the broker would write
  holds an infinite number. The fixed test expects the 400 and the event name,
  for `1e999` and `-1e999`, nested inside a list.
- A test through the `/v1/messages` route: 400, one audit line
  `unsupported_number`, nothing sent to the gateway.
- With the refusal removed (`M-INLINE-1d` in the property mutant list) the
  tests fail. The four mutants for rule P-INLINE-1: 4 caught.
- Rule P-INLINE-1 in `workflow/verification/properties/rules.md` says the new
  refusal. No concept changed, so no diagram.

## The independent verifier

Verdict: "holds with caveats". It compared the function with the one on `main`
on about 75 bodies: they differ only where `main` wrote `Infinity`. Every body
returned was readable by the gateway, across large and tiny numbers, `-0.0`,
4,300-digit integers, lone surrogates and odd characters. The only error the
writer raised under the new `except` was the one for such numbers. The answer
and the audit line carried nothing from the body. Eight of its own mutants were
caught.

| Finding | Answer |
| --- | --- |
| No fixed test showed that an ordinary decimal number beside an inline system message is still rewritten. A mutant that refused every top-level decimal survived the P-INLINE-1 tests; the whole broker suite caught it | Fixed: the property test has a fixed example with `0.5`, `1.5e300` and `-0.0`. The verifier's mutant is now caught by the P-INLINE-1 tests alone |
| The broker's README said what is refused and did not name the new refusal | Fixed |
| A body nested about 63,000 to 118,000 deep, with an inline system message, is read but cannot be written back on Python 3.14: `RecursionError`, a 500, and `invocation_failed` in the log. The same on `main`; not seen on Python 3.12. Not mislabelled as `unsupported_number` | Not from this change, and outside the approved plan. Filed on the backlog; its plan needs approval too |
| One ordering change: a body with such a number that would also be over the size limit after the rewrite got a 413 and now gets the 400 | Accepted: either answer is a correct refusal |
| A mutant that widened the `except` to every error survived | Accepted: only the nesting case above could tell the two apart |

## Checks run

Offline, on this Mac (Python 3.14.7), 2026-12-07: broker 156 passed and 15
skipped (hardware signer); gateway 362 passed; lint and the documentation check
pass. No test in either suite is marked as expected to fail any more.

Offline, on Linux in a `python:3.12-slim` container (Python 3.12.16), from an
export of the commit under the home folder, before the verifier's two fixes:
gateway 361 passed and 1 skipped; broker 156 passed and 15 skipped. The two
fixes added one fixed example and one README sentence.

No live lab run, as the plan says: only a body with a number that is not finite
behaves differently, and the lab's flow sends none.
