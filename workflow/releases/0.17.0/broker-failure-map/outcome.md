# Outcome: broker-failure-map

Status: built, not merged.

## What was built

- [The broker's failure points](../../../../docs/broker-failure-points.md): 148
  rows, 69 of them protecting checks, each with what is seen, its test and its
  proof.
- [Where the broker can fail, and what stands behind it](../../../../docs/concepts/broker-failure-map.md):
  the same in three diagrams, and which rules a server enforces again.
- Tests for the protecting checks that had none, and deliberate mistakes for
  those whose test had no proof: 80 entries in `mutants.toml` (M-FMAP) and two in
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

## Checks that have no proof of their own

Named in [the page](../../../../docs/broker-failure-points.md#protecting-checks-without-a-proof-of-their-own).
