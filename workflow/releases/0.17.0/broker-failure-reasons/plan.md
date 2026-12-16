# Plan: broker-failure-reasons

Consumes: [spec.md](spec.md)

**Design summary.** One new module, `components/broker/broker_reasons.py`, holds
every phrase and the choice between them. `broker.py` only says where it is: a
failure is marked with the stage it happened in (`with stage("authority"):`), the
innermost mark stays, and `main` asks `reason(error)` for the phrase. The error
keeps its type and its text, so no caller and no existing test sees a difference.

Considered and not taken: a new kind of error for each cause, which would change
what some forty places raise; and one "current stage" variable, which a renewal
running beside a session would overwrite.

No plan approval was asked for: no check of a key, a token or the local boundary
changes. If one has to, the work stops and the owner is asked.

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | The sign-in keeps why it failed: errors of their own for a browser that does not open, a time that ran out, and a Keycloak that is not as expected; the failure met while redeeming the code is passed on | Sign-in suite passes, with tests for each | **done** |
| 2 | `broker_reasons.py`, the marks in `broker.py`, `main` prints the line, unexpected errors included | A test for each row of the spec's table; the marker test; the fixed-list test | **done** |
| 3 | Deliberate mistakes M-REASON-1 and on; entries that quote changed lines corrected | Each caught; the whole list rerun | **done** |
| 4 | The pages named in the spec | Docs check; no page says "no reason" | **done** |
| 5 | All suites; Linux with Python 3.12; the real broker on this Mac with a refused key, Keycloak down and a missing authority file | All pass; three different lines | **done** |
| 6 | Independent verifier; findings answered in `outcome.md`; roadmap; pull request | Every check line read | **done** up to the merge, which is the owner's |

**Risks.** A phrase that names the wrong cause is worse than none. Early sign: a
cause that can only be told by an error's text. Then the phrase says less. An
entry in the list of deliberate mistakes may quote a line that moved: unit 3.
