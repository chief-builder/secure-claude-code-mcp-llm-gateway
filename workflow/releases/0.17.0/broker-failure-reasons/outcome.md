# Outcome: broker-failure-reasons

Status: built and verified; merged on 2026-12-15 (pull request 134) and released in 0.17.0.

## What was built

- The broker prints one line, `The broker stopped: …`, whenever it ends with
  `session_failed`. [What each line says](../../../../docs/broker-failure-points.md#what-the-broker-says-when-it-stops).
- `components/broker/broker_reasons.py` holds every phrase and chooses one by the
  stage the broker was in and the type of the error, never by the error's text.
  [How, in a diagram](../../../../docs/concepts/broker-failure-map.md#how-the-broker-says-why-it-stopped).
- An error the broker does not expect no longer ends in a Python traceback. This
  closes `broker-unnamed-errors`.
- The sign-in (`components/oauth-lab/login.py`) keeps why it failed.

No check of a key, a token or the local boundary changed, so no plan approval was
asked for. No accepted protocol behavior changed, so there was no live lab run.

## What was run, all on 2026-12-15

| What | Result |
|---|---|
| The real broker on the owner's Mac: Keycloak down, an authority file missing, a key folder others can enter, no Claude Code, a helper that is none | five different lines, each right |
| All suites on the owner's Mac | passed: mock-llm 27, mock-mcp 33, oauth-lab 160 (23 skipped), oauth-as 275 (16 skipped), gateway 670, broker 419 (66 skipped), tools 185 |
| Sign-in and broker suites on Linux, Python 3.12, in a container | 160 and 415 passed; 23 and 70 skipped |
| The three offline checks with the real Claude Code | passed |
| The whole main list of deliberate mistakes, on the final code | 364 of 364 caught |
| CI run 49698953998: all eight jobs; the broker suite on Windows with 392 passed and 93 skipped, and the two Windows lists | passed; 19 of 19 and 15 of 15 caught |

The hardware tests and the live Keycloak tests were skipped. Nothing was run by
hand on Windows.

## Which checks were weakened on purpose

Fourteen deliberate mistakes, M-REASON-1a to 1n: among them the error's text
printed, one server named as another, an unexpected error let through, and the
first error hidden by a failed clearing-up. Each was caught.

## The verifier's findings and their answers

It ran the first version and found that the line could name the wrong cause.

1. **Keycloak answering 302, 404 or 429 was called an unexpected error.** Fixed;
   the test tries four statuses on each server.
2. **A listener that crashed was called a failed clearing-up**, and
3. **so was any failure followed by a clearing-up that failed.** Fixed: the first
   error stays the reason.
4. **An authority file's path through another file, a loop of links or a name too
   long was called a server that is down.** Fixed.
5. **A connection lost while the code was redeemed was called a refusal.** Fixed in
   `login.py`.
6. **A certificate not valid yet, and a port that speaks plain HTTP, got untrue
   phrases.** Each has its own now.
7. **A dead signing helper was blamed for what a server did.** Fixed.

The Linux run found one more: a connection lost midway was called a server
without HTTPS. Fixed, with a test.

## Decided on the owner's behalf

- Five phrases were added to the approved table, because no other would have been
  true: the authorization server's keys, the private folder, expired tokens, a
  certificate not valid yet, and a server without HTTPS.
- While the code is redeemed, a lost connection now gives the browser the answer
  "Login failed", where it got none.
