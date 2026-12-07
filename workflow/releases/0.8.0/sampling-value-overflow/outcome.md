# Outcome: sampling-value-overflow

Release: 0.8.0 · Roadmap line: `sampling-value-overflow` · A bug fix · Written 2026-12-06

## The bug

Finding F-1 of [`verify-properties`](../verify-properties/outcome.md). A whole
number of about 1.8 × 10^308 or more, positive or negative, as `temperature` or
`top_p` made `prepare` in `components/gateway/bedrock.py` raise `OverflowError`:
`math.isfinite` turns its argument into a float first. The gateway answered 500
with the plain text `Internal Server Error` and no request ID, where 400 was due.

## The fix

`prepare` now checks only that the value is from 0 to 1. That comparison never
raises for a whole number of any size, and it refuses infinity by itself, so
the call to `math.isfinite` is gone. Python's JSON reader cannot produce a
not-a-number value here: the gateway's reader refuses the constant.

No change to token validation, DPoP, replay protection, key handling or the
broker's local boundary, so no plan approval was needed.

## How it was shown

- The seven tests that were marked as expected to fail are ordinary tests now
  and pass: the rule's generated test, four at `prepare` (both fields, both
  signs) and two through the running gateway. The two gateway tests now also
  check the request ID and the kind of error in the body.
- The check as it was (`float()` before the comparison) is in the mutant list
  as `M-PREPARE-1b`, and the seven tests fail on it.
- `uv run python .claude/skills/verify-properties/scripts/mutants.py`, before
  the call was removed: 136 mutants, 136 caught. After it, the six that touch
  `prepare` were run again: 6 of 6 caught. A seventh, written to show that the
  range check refuses a not-a-number value, was dropped: no test can catch it,
  because the JSON reader never produces one.

## The independent verifier

Verdict: "holds".

| Finding | Answer |
| --- | --- |
| No value of either field changes sides or still raises; 48 other malformed bodies through the gateway gave no 500 | Nothing to do |
| `math.isfinite` had become dead code | Removed |
| The two gateway tests checked only the status code | They check the request ID and the error kind as well |
| Not a defect, not confirmed: a lone surrogate character as `system` is accepted by `prepare`. No failure was shown; what the real AWS client does with it is untested | Noted here only |

## Checks run

Offline, on this Mac (Python 3.14.7), 2026-12-06: gateway 346 passed and 12
expected failures (the other findings); broker 152 passed, 15 skipped and 2
expected failures; lint and the documentation check pass. The broker suite was
run because it imports the gateway.

Not run: a live Bedrock call. The change is to the answer for a request that
was never valid, not to an accepted protocol behavior, and the owner runs AWS.
