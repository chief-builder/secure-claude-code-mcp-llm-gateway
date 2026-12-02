# Plan: signer-failure-reporting

Date: 2026-12-02
Playbook: bug fix
Roadmap line: signer-failure-reporting (capability: Local credential broker)
Status: **approved** (2026-12-02), with one addition asked for by the owner: a documentation page on error handling (unit 3a)

## The defect

When the Secure Enclave helper dies or refuses while the broker is handling a
request, the broker's reply and its log are wrong.

| Path | Reply today | Log today |
|---|---|---|
| Tool call (`/mcp`) | 500, plain text, no request ID | no line at all |
| Model request (`/v1/messages`) | 500, plain text, no request ID | `invocation_succeeded` |

Nothing is sent to either gateway, and the broker ends the session within a moment
because it watches the helper. So it fails closed. What is wrong is the evidence: a
reader of the log sees a success, or nothing, where a request failed.

## Reproduced

Offline, on `main` at `2e0ab33`: a broker app whose proof client raises the error
the hardware client raises (`ValueError`, "Hardware signer unavailable"). One
request to each path gave exactly the table above; neither stand-in gateway
received a request.

## Root cause

Two assumptions, one in each file.

1. **The broker assumes signing cannot fail.** `forward_mcp` and
   `BrokerInvocation.open_upstream` in `components/broker/broker.py` call
   `session.proof.sign(...)` with nothing around it. That was true of the software
   key. The hardware client raises `ValueError`, which neither path treats as a
   failure of the request, so it escapes as an unhandled error.
2. **The shared request handler assumes success until told otherwise.**
   `Invocation.__call__` in `components/gateway/gateway.py` starts with the event
   `invocation_succeeded` and changes it only for failures it knows about. Any
   other error leaves that name in place, and it is logged on the way out. The
   broker's model path inherits this, and so does the LLM gateway. (Corrected
   after verification: the MCP gateway does not use this handler.)

## The fix

1. **Broker.** One small function, `sign(session, endpoint, token)`, used by both
   paths. If the proof client raises `ValueError` it marks the session inactive and
   raises the broker's ordinary failure: status 503, event `signer_unavailable`.
   From there the existing code does the rest: a JSON error reply with a request
   ID, one audit line, nothing sent on. Later requests in the moment before the
   broker shuts down get the existing `session_expired` refusal.
2. **Shared handler.** In `Invocation.__call__`, an error that is none of the known
   kinds sets the event to `invocation_failed` before it is passed on. The reply in
   that case stays what it is today. This is three lines in the gateway's file and
   changes what the LLM gateway and the broker's model path log for an unexpected
   error (corrected after verification: not the MCP gateway); it changes no check, no
   token handling and no reply.

Not changed: the signer, `hardware_signer.py`, how proofs are made or checked, what
the helper is asked to sign, and when the session ends.

**Alternative considered.** Fix only the broker (part 1). The reported symptom
would be gone, but the next unexpected error anywhere in the three services would
again be logged as a success. Part 2 is the cause of the untrue log line, so it is
included; it can be dropped at approval.

## Units

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | Failing tests: a signer that fails on the MCP path and on the model path, each expecting 503, a request ID, one `signer_unavailable` line, no `invocation_succeeded`, nothing sent on, and the session inactive | the new tests fail on `main`'s code for the reasons in the table above | **done** |
| 2 | The broker's `sign` function, used by both paths | unit 1's tests pass; `broker` suite passes | **done** |
| 3 | A failing test for an unexpected error in the shared handler, then the `invocation_failed` event | the test fails before and passes after; `gateway` and `broker` suites pass | **done** |
| 3a | A new explanation page, `docs/concepts/when-a-request-fails.md`, with two diagrams, listed in the documentation index | documentation check passes; both diagrams rendered and looked at | **done** |
| 4 | Show the checks are tested: remove the `ValueError` handling, then the `invocation_failed` line, each on its own | at least one test fails for each; file restored; results in the outcome record | **done** |
| 5 | All suites, lint, documentation check; the hardware tests with the signer built | reported with what was offline, what was hardware, what skipped | **done** |
| 6 | Live hardware run from a fresh clone: start the broker in MCP mode with `--secure-signer`, kill the helper during the session, read the broker's log | the log shows `signer_unavailable` or a clean session end, never `invocation_succeeded` for a failed request; recorded in the outcome | **done** |
| 7 | Independent verification, then roadmap row to `shipped`, outcome record, pull request | verifier's findings answered; every CI line read | **done** |

## Risks

- **The live run may not catch the moment.** The broker shuts down about a tenth of
  a second after the helper dies, so a request has to be in flight just then. If
  the live run only ever shows a clean shutdown, the outcome says so plainly and
  the offline tests are the proof of the new reply.
- **The 503 message text.** The shared error table words 503 as "Authorization
  service unavailable". It is close enough for a signer; changing the table would
  touch every service's replies, so it is left alone.
- **Noticed, not fixed here.** A hardware proof is requested with a blocking call
  that can wait up to five seconds inside the broker's event loop. It is older
  than this task and is filed in the backlog.
