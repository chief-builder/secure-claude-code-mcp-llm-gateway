# Outcome: broker-mcp-endpoint

Consumes: [spec.md](spec.md), [plan.md](plan.md)
Date: 2026-11-28

## What was built

An optional MCP mode in `components/broker/broker.py`, switched on by
`--mcp-gateway-ca`. The broker exchanges one sign-in for a model token and an MCP
token, verifies both, and answers `POST /mcp` on its local listener behind the same
checks as model calls. It relays the body and the three MCP headers to the MCP
gateway with the MCP token and a fresh proof. Claude Code is given a private
configuration file that names the broker as its one MCP server, and the broker
prints the tools Claude Code listed.

## Differences from the spec and plan

- Units 2 to 4 share one commit, as in the previous task: the handler, the token
  handling and the launch could not be tested in slices.
- In MCP mode Claude Code's standard input is closed. Otherwise it waits three
  seconds for input when it is not started from a terminal.
- The existing tests are in `tests/test_broker.py`, unmodified. The new ones are
  in `tests/test_broker_mcp.py`.

## Decided on the owner's behalf

- The broker refuses, locally, a request with more than one value for an MCP
  header, or a value that is not printable ASCII or is over 1,024 characters. The
  spec said the broker passes the three headers on; this keeps what it passes on
  well formed.
- A reply from the MCP gateway that has a body which is not JSON becomes 502.

## What was run

Offline:

| Check | Result |
|---|---|
| `broker` suite | 82 passed, 6 skipped (need the hardware signer). The 13 existing tests are unmodified |
| `gateway`, `oauth-as`, `mock-mcp`, `mock-llm` suites | 160, 88, 28 and 8 passed |
| `oauth-lab` suite | 34 passed, 11 skipped (need Keycloak) |
| `tools` suite, lint, documentation check | 28 passed; no problems |
| `manual_claude_check.py --mcp`: the real Claude Code 2.1.331 through the broker's MCP mode, both gateways, the mock model and the SDK-built mock tool server, in one process | `MCP tools: mcp__lab__lab_echo`, the model's reply, and `Offline Claude Code MCP check passed` |
| `manual_claude_check.py` with no option, the existing check | Passed |

Live, on one Mac, from a fresh clone of the branch under the home folder, on
2026-11-28:

1. Quickstart steps 1 to 5, the setup block from `README-mcp.md` pasted into a
   default interactive shell, and all six services started with the documented
   commands: Keycloak, the mock model, the authorization server, the LLM gateway,
   the mock tool server and the MCP gateway.
2. The broker, started with the command now in `README-mcp.md`, with the owner
   signing in to Keycloak as the synthetic user. It ended with:

```text
MCP tools: mcp__lab__lab_echo
MOCK_OK — Local inference working
```

The logs for that run, request IDs removed. The broker:

```text
broker event=software_signer_selected
broker event=login_succeeded
broker event=exchange_verified
broker event=mcp_gateway_nonce_required
broker event=mcp_gateway_response
broker event=mcp_request_relayed
broker event=mcp_gateway_response
broker event=mcp_request_relayed
broker event=gateway_nonce_required
broker event=gateway_response
broker event=invocation_succeeded
```

The MCP gateway logged `discovered` and `tools_listed` for
`synthetic-gateway-subject-01`; the LLM gateway logged one successful call; the
authorization server logged two successful exchanges from the one sign-in.
Afterwards every service was stopped, Keycloak removed, and the run's keys and the
clone deleted.

Not run live: the broker's refusals, and anything with the hardware signer. A tool
call through the broker was not run at all, live or offline with the real Claude
Code, because no model in the lab asks for one; an offline test does send a tool
call through the broker to the real MCP gateway and mock tool server.

## Checks shown to be tested

Each change was made on its own, the `broker` suite run, and the file restored.
The final list has 53 changes and all are caught. Of the first 37, three were
missed on the first pass: the two session checks masked each other, and the
configuration file's mode was hidden by the test machine's own restrictive
default. Verification then found ten more that no test caught. Tests were added
for all of them, and the changes that came with the fixes joined the list. One
check added during the fixes turned out to be redundant when its removal changed
nothing; it was deleted instead of being tested.

- *Local boundary.* The local checks skipped on the MCP path; `Host` not checked;
  `Origin` and forwarding headers allowed; `x-forwarded` headers allowed; the
  secret not compared; the session not checked when the request arrives; the
  session not checked before signing; `/mcp` existing without MCP mode.
- *What is sent on.* The model token sent to the MCP gateway; the proof made for
  the LLM gateway's address; an extra header passed on; duplicate MCP headers
  allowed; MCP header values unchecked; request size unlimited; content type
  unchecked; several content types allowed; a query string allowed; more of the
  caller's headers passed on; no time limit on the local body; the session lock
  not taken; the session checked once and not before each proof.
- *Gateway replies.* Any 401 retried as a nonce challenge; the nonce's format
  unchecked; a nonce challenge retried without limit; the gateway's 401 and 403
  passed to Claude Code; reply size unlimited; reply type unchecked; a gateway
  header passed to Claude Code; several challenges accepted as a nonce challenge;
  the gateway's request ID logged unchecked.
- *Tokens at startup.* The MCP token's audience, scope or key binding not
  verified; the MCP gateway's health not checked; the session outliving the MCP
  token; the MCP token not requested.
- *Launching Claude Code.* The configuration file readable by others; the secret
  on the command line; something extra written into the file; built-in tools
  enabled; report tool names unchecked; an unreadable report treated as success,
  or always as exit code 1; a reply marked as an error treated as success; a
  later tool list replacing the first; deep nesting stopping the report reader;
  the broker waiting for the output to close; the configuration file replacing an
  existing one; Claude Code's input left open; the broker's end of the report
  pipe left open; MCP mode allowed with the text
  profile; MCP mode allowed with the hardware signer.

## Verification

An independent verifier agent tried to get past the broker's local boundary and
to mix up the two tokens, and could not. It sent 65 hand-written requests to a
running broker, ran ten misbehaving stand-ins for Claude Code, and made 30
changes of its own to the code. It did find the following, all acted on:

1. *The documentation said two things about MCP that were wrong as worded,* and
   the owner had been told the same in conversation. "The arguments are not
   copied" is true of the lab's tools only: a tool can mark an argument to be
   copied into an `Mcp-Param` header. And the revision header was not new in
   2026-07-28; it dates from 2025-06-18, and what is new is the method and name
   headers and the requirement that all three match the body. `mcp-request.md`
   now says both correctly, and says the lab does not pass `Mcp-Param` headers on.
2. *Deeply nested output from Claude Code stopped the report reader,* leaving the
   child blocked on a full pipe until the session timed out, about six minutes in
   a real session. The reader now skips what it cannot parse.
3. *A process started by Claude Code that kept its output open lost a complete
   report.* The broker now uses what has been read after five seconds.
4. *Ten checks could be removed with every test still passing.* Tests added,
   including that a gateway's request ID reaches the log only in the expected
   form.
5. *A reply Claude Code marks as an error was printed as a success.* It is now a
   failure. The first tool list reported is the one printed.

6. *CI failed where this Mac passed.* The test for finding 3 timed out on CI's
   Python 3.12 and its 3.14. Before a recent 3.14 release, Python does not report
   that a child process has exited while something the child started still holds
   its output open, so the broker would have waited out the whole session. The
   broker now creates and owns the pipe it reads the report from, which removes
   the dependence. The suite was then run in Linux containers on Python 3.12.16
   and 3.14.7: 82 passed and 6 skipped on both. The lesson is in
   `workflow/PROJECT.md`.

Left as they are, and documented: MCP requests wait behind a streaming model
reply, because one signer makes one proof at a time; and the offline check with
the real Claude Code starts at `launch`, so it does not cover the token checks at
startup, which have their own tests and were covered by the live run.

The fixes above were made after the first live run. At the owner's request the
live run was repeated on the final code (commit `32d399e`) on 2026-11-28, from a
fresh clone, with all six services and the owner signing in. The result and every
log line were the same as the first run: the broker ended with
`MCP tools: mcp__lab__lab_echo` and `MOCK_OK — Local inference working` and exit
code 0, the MCP gateway logged `discovered` and `tools_listed` for the synthetic
user, the LLM gateway logged one successful call, and the authorization server
logged two exchanges. Everything was then stopped and deleted.

Not verified by anyone: that the Mermaid diagrams render on GitHub.
