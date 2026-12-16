# Outcome: broker-failure-map

Status: built and verified; merged on 2026-12-15 (pull request 132) and released in 0.17.0.

## What was built

- [The broker's failure points](../../../../docs/broker-failure-points.md): 151
  rows, 71 of them protecting checks, each with what is seen, its test and its
  proof.
- [Where the broker can fail, and what stands behind it](../../../../docs/concepts/broker-failure-map.md):
  the same in three diagrams, and which rules a server enforces again.
- Tests for the protecting checks that had none, and deliberate mistakes for
  those whose test had no proof: 89 entries in `mutants.toml` (M-FMAP) and two in
  `mutants-windows.toml` (W-BROKER-9 and W-BROKER-10).
- A 24th known limitation: the rules that only the broker applies.

No program code changed. No check was found that does not hold.

The counts differ from the spec's 143 and 60. Writing the page split some of the
explorers' rows and joined others.

## The seven faults

Run on 2026-12-15 on the owner's Mac, with stand-ins for Keycloak, the
authorization server and the gateways. Nothing was fixed.

| # | What was done | What was seen | Filed as |
|---|---|---|---|
| 1 | The signing helper's process was killed one second into a session | `session_cancelled`, exit 130, nothing printed | `broker-helper-death-exit-code` |
| 2 | The gateway answered 429, then 403, then 413 | 502 each time, `invalid_gateway_response` | `broker-gateway-status-lost` |
| 3 | A key folder others can enter; Keycloak down; the gateway down | the same two lines each time, `software_signer_selected` and `session_failed`, exit 1 | `broker-failure-reasons`, already in this release |
| 4 | A client key on a curve the library does not know | a traceback, `UnsupportedAlgorithm`. `RuntimeError` and `RecursionError` do the same when put there on purpose; `termios.error` and `webbrowser.Error` were only read | `broker-unnamed-errors` |
| 5 | A request still in progress when Claude Code ended | exit 0: no fault. With the listener's stop delayed on purpose by 7 seconds: `session_failed`, exit 1 | `broker-slow-listener-fails-session` |
| 6 | A reply of one byte over 1 MB | 502, `mock_response_too_large` | `broker-long-reply-name` |
| 7 | A request of 30,000 characters to the helper | "Hardware signer unavailable"; the helper was still open and signed the next request | on the backlog since 0.11.0 |

## What was run, all on 2026-12-15

| What | Result |
|---|---|
| Whole main list of deliberate mistakes, before the verifier's findings | 341 of 341 caught |
| The nine entries added after them | 9 of 9 caught |
| Broker, sign-in and gateway suites in a `python:3.12-slim` container, before the findings | 318, 154 and 669 passed; 66, 23 and 1 skipped |
| CI run 49666482239: all eight jobs, with the new Windows test and its two entries | passed, both caught |
| Whole main list again, on the final code | 350 of 350 caught |
| All suites on the owner's Mac, on the final code | passed: mock-llm 27, mock-mcp 33, oauth-lab 155 (23 skipped), oauth-as 275 (16 skipped), gateway 670, broker 320 (66 skipped), tools 185 |
| CI run 49669650682, on the final code | passed |
| The three diagrams on GitHub | drawn |

The hardware tests and the live Keycloak tests were skipped: no check or
program code changed.

## The verifier's findings and their answers

1. **With the real client, a failing signing helper ends an interactive session
   with exit 130, not with the closing line the pages promised.** The verifier
   ran it five times. The pages and the broker's README, which said so before
   this task, are corrected; the backlog line covers both kinds of session. Not
   fixed, by the owner's choice for all faults.
2. **The check of a server's certificate was missing from the list, and no
   offline test noticed its removal.** A test with a real HTTPS server on
   loopback now shows three refusals: another authority, another name, an
   expired certificate. Entries M-FMAP-1a to 1d.
3. **The check that a renewal is for the same person and sign-in was missing.**
   Row added, with M-FMAP-10l and 10m.
4. **Three checks without proof were not named.** Two have entries now
   (M-FMAP-4x, 4y, 4z); the callback's path is named as checked twice. `S256`
   missing from a list had no test; a case was added.
5. **Six "what is seen" cells were wrong.** Corrected.
6. **Other paths and methods had no row.** Added.
7. **"Accept any tools" was too broad for Bedrock.** Corrected: up to sixteen, of
   any name.
8. **Two loose sentences on the concept page.** Corrected.

## Checks that have no proof of their own

Named in [the page](../../../../docs/broker-failure-points.md#protecting-checks-without-a-proof-of-their-own).
