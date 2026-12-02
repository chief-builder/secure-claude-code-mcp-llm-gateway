# Outcome: signer-failure-reporting

Consumes: [plan.md](plan.md)
Date: 2026-12-02

## Root cause

Two assumptions. The broker assumed that asking for a proof could not fail, which
was true of the software key and is not true of the hardware signer. And the request
handler the three services share assumed a request had succeeded unless it was told
about a failure it knew, so an unplanned error was logged as `invocation_succeeded`.

## What was changed

- **The broker reports a stopped signer as a failed request.** A new function,
  `sign`, in `components/broker/broker.py` is the one place both paths ask for a
  proof. If the proof client fails in any way it marks the session inactive and raises the
  broker's ordinary failure: status 503, event `signer_unavailable`. The reply is
  the usual JSON error with a request ID, one audit line is written, and nothing is
  sent to a gateway.
- **No service logs a success for an unplanned error.** `Invocation.__call__` in
  `components/gateway/gateway.py` sets the event to `invocation_failed` for an
  error of no known kind, then passes the error on as before. A failure that
  already has a name keeps it. This handler serves the LLM gateway and the
  broker's model path; the plan wrongly said it also serves the MCP gateway.
- **Documentation.** A new page,
  [When a request fails](../../../../docs/concepts/when-a-request-fails.md), asked
  for by the owner when approving the plan: the rule every service follows, the
  status codes and event names, a worked example of the signer stopping, and two
  diagrams. It is listed in the documentation index.

## Differences from the plan

- The documentation page was added at approval (unit 3a).
- Two hardware tests were added that the plan did not list.
- After verification, `sign` catches any error from the proof client, not only the
  one kind the plan named, because the hardware client can let another kind out
  (see Verification).

## Decided on the owner's behalf

- The status is 503 and the reply's fixed text is "Authorization service
  unavailable", the wording the shared error table already has for 503. Changing
  the table would change every service's replies.
- The count of hardware tests in the root README, the broker README and
  `workflow/PROJECT.md` went from 13 to 15, and the broker README's expected result
  from "82 passed and 13 skipped" to "90 passed and 15 skipped".
- A blocking call that can stall the broker for up to five seconds while it waits
  for a hardware proof was noticed and filed in the backlog, not fixed.
- The live run used its own lab folder (`LAB_HOME`, the documented override).

## What was run

On the final code, on this Mac:

| Check | Kind | Result |
|---|---|---|
| `broker` suite with the signer built and `SECURE_SIGNER_TEST_BINARY` set | hardware | 105 passed, none skipped |
| `broker` suite without it | offline | 90 passed, 15 skipped (the hardware tests) |
| `gateway`, `oauth-as`, `mock-mcp`, `mock-llm` suites | offline | 179, 98, 28 and 27 passed |
| `oauth-lab` suite | offline | 34 passed, 11 skipped (need Keycloak) |
| `tools` suite, lint, documentation check | offline | 28 passed; no problems |

The new tests fail on `main`'s code: the two broker cases with the unhandled
`ValueError`, the shared-handler case because the log line read
`invocation_succeeded`.

Not run on Linux: the change starts no process differently.

### Live hardware run

On one Mac, from a fresh clone of the branch (commit `cfc6048`) under the home
folder, on 2026-12-02. The lab was created with the setup blocks from
`docs/quickstart.md` and `components/gateway/README-mcp.md`; Keycloak, the mock
model, the authorization server, both gateways and the mock tool server were
started with their documented commands and passed their health checks. The signer
was built from the clone to a path outside it. The broker was started in MCP mode
with `--secure-signer`. A small script watched the broker's output and killed the
signer helper, and only the helper, as soon as the first tool request had been
relayed.

The broker's output, request IDs removed:

```text
broker event=hardware_signer_selected
broker event=login_succeeded
broker event=exchange_verified
broker event=mcp_gateway_nonce_required
broker event=mcp_gateway_response
broker event=mcp_request_relayed
broker event=mcp_gateway_response
broker event=mcp_request_relayed
broker event=signer_unavailable
broker event=session_cancelled
```

The broker then shut down and exited with code 130. The run caught the moment the
plan said it might miss: one request arrived after the helper died and before the
broker shut down, and it was logged as `signer_unavailable`. The LLM gateway logged
no request at all during the run, and the MCP gateway logged only the two requests
relayed before the helper was killed, so nothing was sent on for the failed one.
`invocation_succeeded` does not appear.

Two earlier attempts do not count and are recorded for honesty:

1. The first kill command matched the broker's own command line as well as the
   helper's, so it killed both. The owner had signed in. Nothing about the fix can
   be read from it. The command was corrected to match the helper's process only.
2. The second ended with `session_failed` because the sign-in page was not
   completed.

The third attempt needed no sign-in page: the browser still held the Keycloak
session from the first.

The live run was at commit `cfc6048`. The verifier's findings then changed code:
`sign` now catches every kind of error, where it caught one, and a named failure
keeps its name in the shared handler. A killed helper raises the kind of error that
was already caught, so the path the live run exercised is the same code. The live
run was not repeated; all suites, the hardware tests included, were run again on
the final code.

Not seen live: which of the two paths the failed request was on (the broker's line
does not say; the gateways' logs show it was not sent on either), the reply Claude
Code received, and a helper that refuses rather than dies. The offline and hardware
tests cover the reply and the refusal.

## Checks shown to be tested

Each change was made on its own, the suite run, and the file restored. All twelve
were caught on the final code. Six were tried before verification; the verifier
then found four that no test caught, tests were added, and the list was run again.

| Change | Test that failed |
|---|---|
| `sign` does not handle the signer's error | `test_a_failed_signer_is_reported_as_a_failed_request` |
| `sign` handles only one kind of error | the same test (the unplanned-error cases) |
| The session is left active | the same test |
| The MCP path calls the signer directly | the same test (`/mcp`) |
| The model path calls the signer directly | the same test (`/v1/messages`) |
| The MCP path calls it directly on the attempt after a nonce challenge (verifier) | the same test (`/mcp`, second proof) |
| The model path does the same (verifier) | the same test (`/v1/messages`, second proof) |
| Status 502 in place of 503 | the same test |
| A challenge header added to the 503 (verifier) | the same test |
| `invocation_failed` never set | `test_an_unexpected_error_is_not_logged_as_a_success` |
| Only one kind of unplanned error counted (verifier) | the same test (second error kind) |
| A named failure renamed to `invocation_failed` | `test_a_named_failure_keeps_its_name_when_its_reply_cannot_be_sent` |

## Verification

An independent verifier agent ran the suites, the hardware tests included, drove the
real signer through the broker with the helper killed and with it frozen, and built
a stand-in helper that answers badly. With the real signer both paths gave the 503,
one `signer_unavailable` line, nothing sent on and a 401 afterwards. It found the
following.

1. *A helper that answers with a malformed line got past the fix.* The hardware
   client lets that error out as a kind the broker's `sign` did not catch, so the
   tool path again gave a bare 500 with no log line and the session stayed active.
   The shipped helper only writes well-formed answers, so this needs a faulty or
   replaced helper, and nothing was sent on. Fixed: `sign` now catches any error.
   The hardware client still leaves such a helper running until the broker exits;
   changing it is key-handling code outside the approved plan, so it is filed in
   the backlog.
2. *The new `invocation_failed` could overwrite a correct name.* If a named failure's
   reply could not be sent, the log lost the name. Fixed, with a test.
3. *Four changes no test caught*, marked "verifier" above. Tests added.
4. *Five inaccuracies in the new documentation page, and two lines of the plan.*
   The page said every service logs `invocation_failed`; only the model path does.
   It described the MCP gateway's refusals and the broker's handling of a refused
   credential too broadly. All corrected, and the page's Limits section now says
   what is still reported poorly.
5. *Older wrong names, not fixed.* An operating-system error on the model path is
   logged as `client_disconnected`, and the MCP gateway, the broker's tool path and
   the authorization server write no line for an unplanned error. None is logged as
   a success. Filed in the backlog.

The new page was opened on GitHub from the pushed branch: the first diagram was
seen rendered, and the second was drawn at its expected size but not looked at
there. Both were looked at in a local render with the Mermaid version GitHub uses.
