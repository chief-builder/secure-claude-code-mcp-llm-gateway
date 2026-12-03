# Outcome: remaining-error-names

Consumes: [plan.md](plan.md) · Recorded 2026-12-03

## What was wrong, and the fix

In each case the request already failed closed. What was wrong was the name in the
log, or that there was no log line.

**A. A broken connection to the authorization server was logged as the replay
store's.** `Trust.key` in `components/gateway/gateway.py` handled only the HTTP
library's own errors; an operating-system error went up to the request handler's
clause for the replay store. It is now handled where it happens: 503
`trust_unavailable`, or keys already checked keep serving until their own expiry,
as for any other connection error. `UpstreamTrust.ready` in
`components/oauth-as/app.py` got the same change; there the error used to leave
the handler as an unplanned error.

**B. On the model path a model-server error was logged as the caller
disconnecting.** `Invocation.__call__` took every operating-system error for the
caller going away. Now only an error while writing to the caller is one. Any other
is the model server's: 502, `mock_failed` or `bedrock_failed` in the LLM gateway,
`gateway_failed` in the broker, which inherits the code. A failure already named
keeps its name if its reply cannot be written.

**C. An unplanned error wrote no audit line.** Five handlers gained a last clause
that writes one line and passes the error on unchanged: `invocation_failed` (LLM
gateway, and the broker's `/v1/messages`), `request_failed` (MCP gateway, with the
user and tool once the token and policy have settled them), `mcp_request_failed`
(broker `/mcp`), `exchange_failed` (authorization server `/token`).

**Found by the verifier and fixed here:** the broker's `/mcp` had defect B's twin.
A broken connection to the MCP gateway that the HTTP library did not wrap is now
502 `mcp_gateway_failed`.

## Proof

**Offline, run on this Mac (Python 3.14):** mock-llm 27 passed; mock-mcp 28;
oauth-lab 34 passed, 11 skipped (live Keycloak tests, need `LAB_TLS_DIR`);
oauth-as 105; gateway 259; broker 135 passed, 15 skipped (hardware signer tests,
need `SECURE_SIGNER_TEST_BINARY`); tools 151; lint; docs check.

**On Linux with Python 3.12,** in a `python:3.12-slim` container from a clone under
the home folder, at the final code commit `966ee8c`: oauth-as 105, gateway 259,
broker 135 passed and 15 skipped.

**The new tests fail on the old code.** With the source files put back to `main`
and the tests kept, 20 gateway tests failed. The one case that passed is the
control: an error the HTTP library does wrap, which was always named correctly.

**Live lab run, 2026-12-03,** on this Mac from a fresh clone under the home
folder, the lab made by the setup blocks of `docs/quickstart.md` and
`components/gateway/README-mcp.md`, every service started by its documented
command, software key, the owner signing in to Keycloak. The setup blocks were run
as scripts, not pasted: no documented command changed in this task.

- At `ced4900`, then again at `966ee8c` for the broker (the only component whose
  code changed between the two): the broker in MCP mode ended with exit code 0,
  `MCP tools: mcp__lab__lab_echo` and
  `MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}`.
- LLM gateway: `dpop_nonce_required`, `invocation_succeeded` twice. MCP gateway:
  `dpop_nonce_required`, `discovered`, `tools_listed`, `tool_called`.
  Authorization server: `dpop_nonce_required`, `exchange_succeeded` twice. No
  error output in any service.
- This shows the ordinary path is unchanged. It does not show the fixed failures:
  an error the HTTP library does not wrap cannot be produced on demand in the lab,
  so the offline tests are the proof of those.

## The fixes were shown to be tested

Each change was removed or weakened in turn and the suite run; every one failed at
least one test.

| Weakened | Noticed |
|---|---|
| A: `OSError` not caught in the gateway's trust fetch; in the authorization server's | yes; yes |
| A: the trust fetch swallowing every error (verifier) | yes, after a test was added, both services |
| A: the authorization server keeping its keys after a failed refresh (verifier) | yes, after a test was added |
| B: a write error not taken as a disconnect; the disconnect clause removed; a model-server `OSError` not caught; a named event overwritten | yes, all four |
| B: any error while writing taken as a disconnect (verifier) | yes, after a test was added |
| B: the broker without the inherited fix (verifier) | yes, after a broker test was added |
| C: each of the five lines removed | yes, all five |
| C: the MCP gateway's line without the user and tool; with a tool name from the caller's header (verifier); swallowing the error | yes; yes after the test was corrected; yes |
| The broker's `/mcp` without its `OSError` clause | yes |

## The verifier's findings, answered

It found no way the change makes a gateway or the authorization server accept a
token, key or sign-in it refused before, or trust keys longer.

1. **The broker's `/mcp` still did not name an operating-system error from the
   MCP gateway.** *Fixed,* with a test for both broker paths.
2. **Nothing failed if the trust fetch swallowed every error.** *Fixed:* a test in
   each service that a mistake in that code is passed on.
3. **The MCP gateway's new line could have logged a caller-chosen tool name
   unnoticed;** the test never looked for `tool=`. *Fixed.* The code was right.
4. **"Every service writes one line" was overstated.** *Fixed:* the page names
   the five handlers and what writes no line.
5. **The broker's name `gateway_failed` was missing from the page,** and four
   names from its table. *Fixed.*
6. **Smaller unnoticed weakenings** (three). *Fixed with tests,* and the MCP
   gateway now has its own warm-cache test.
7. **To be aware of, unchanged by this task:**
   - With keys in the cache and the authorization server away, a token signed by
     a newly rotated key is answered 401, not 503. The same was already true for
     every other connection error.
   - Under the web server the lab uses, writing to a caller who has left does not
     raise, so B's write-side case is reached only under another server or in
     tests. A disconnect is still noticed as before.

## Decided on the owner's behalf

- The broker's `/mcp` fix (finding 1) was not in the approved plan. It is the
  same defect as B on a path the plan did not list, it changes a 500 into the 502
  the path already gives for other connection errors, and it does not touch the
  broker's local boundary.

## Left as it is

- An unplanned error is still a bare 500 with no request ID in the reply.
- The health, metadata and key-list routes and the two mocks write no line for an
  unplanned error.
