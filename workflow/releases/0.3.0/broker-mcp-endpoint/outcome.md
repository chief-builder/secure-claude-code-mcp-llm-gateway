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
| `broker` suite | 71 passed, 6 skipped (need the hardware signer). The 13 existing tests are unmodified |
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
All 37 are caught. Three were missed on the first pass: the two session checks
masked each other, and the configuration file's mode was hidden by the test
machine's own restrictive default. Tests were added for each.

- *Local boundary.* The local checks skipped on the MCP path; `Host` not checked;
  `Origin` and forwarding headers allowed; `x-forwarded` headers allowed; the
  secret not compared; the session not checked when the request arrives; the
  session not checked before signing; `/mcp` existing without MCP mode.
- *What is sent on.* The model token sent to the MCP gateway; the proof made for
  the LLM gateway's address; an extra header passed on; duplicate MCP headers
  allowed; MCP header values unchecked; request size unlimited; content type
  unchecked; a query string allowed.
- *Gateway replies.* Any 401 retried as a nonce challenge; the nonce's format
  unchecked; a nonce challenge retried without limit; the gateway's 401 and 403
  passed to Claude Code; reply size unlimited; reply type unchecked; a gateway
  header passed to Claude Code.
- *Tokens at startup.* The MCP token's audience, scope or key binding not
  verified; the MCP gateway's health not checked; the session outliving the MCP
  token; the MCP token not requested.
- *Launching Claude Code.* The configuration file readable by others; the secret
  on the command line; something extra written into the file; built-in tools
  enabled; report tool names unchecked; an unreadable report treated as success;
  MCP mode allowed with the text profile; MCP mode allowed with the hardware
  signer.

## Verification

