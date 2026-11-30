# Outcome: scripted-mock-model

Consumes: [spec.md](spec.md), [plan.md](plan.md)
Date: 2026-11-29

## What was built

- **The mock model follows a script.** `scripted_reply` in
  `components/mock-llm/app/main.py` decides the reply from the request alone.
  Offered `lab_echo` and shown no result, it asks for `lab_echo`. Shown a result,
  it replies `MOCK_TOOL_OK — lab_echo returned: ` and the result. Otherwise it
  gives the reply it always gave. It works as JSON and as an event stream, and it
  stores nothing.
- **The broker lets Claude Code call the tool.** In MCP mode it starts Claude Code
  with `--allowedTools mcp__lab`: the tools of the broker's own MCP server may be
  called without asking.
- **The broker accepts the follow-up request.** `mock_compatible_body` moves the
  one system message Claude Code puts among the messages at any conversation
  length, not only in a list of two.
- **Diagrams.** A new section, "How a tool call works", in
  `docs/concepts/claude-code-to-tool-server.md`, asked for by the owner at spec
  approval.

## Differences from the spec and plan

- A tool result marked as an error gets `MOCK_TOOL_FAILED — lab_echo did not run: `
  and the error, not `MOCK_TOOL_OK`. Found by the verifier; the spec was updated.
- A unit 0 was added to the plan for the diagrams.

## Decided on the owner's behalf

- The failure reply above. A refused call printed as "OK" would mislead a reader.
- The mock keeps only the text parts of a tool result, and replaces text that
  cannot be encoded. Before this it answered 500 to two unusual shapes.
- The broker's test pins Claude Code's whole command line in MCP mode, so any new
  option fails a test until the test is changed on purpose.
- Stale test counts in the gateway READMEs were corrected (160 to 163, 63 to 66);
  they were left behind by `tool-list-paging`.

## What was run

Offline, on the final code:

| Check | Result |
|---|---|
| `mock-llm` suite | 27 passed |
| `broker` suite | 82 passed, 6 skipped (need the hardware signer) |
| `gateway`, `oauth-as`, `mock-mcp` suites | 163, 88 and 28 passed |
| `oauth-lab` suite | 34 passed, 11 skipped (need Keycloak) |
| `tools` suite, lint, documentation check | 28 passed; no problems |
| `manual_claude_check.py --mcp`: the real Claude Code 2.1.332 through the broker, both gateways, the mock model and the mock tool server, in one process | The two lines below, a `tool_called` line for `lab_echo`, and `Offline Claude Code MCP check passed` |
| `manual_claude_check.py` with no option | Passed |

On Linux, in a `python:3.12-slim` container (Python 3.12.16), from a clone under
the home folder: `broker` 82 passed and 6 skipped, `mock-llm` 21 passed. This was
run at commit `5e63af1`, before the verifier's fixes. Those fixes changed the mock
model's reply logic and tests only, nothing that starts a process; CI runs both
suites on Linux for the final code.

Live, on one Mac, from a fresh clone of the branch (commit `3bbf856`) under the
home folder, on 2026-11-29:

1. Quickstart step 2 and the setup block from `README-mcp.md`, pasted into a
   default interactive shell. Then Keycloak, the mock model, the authorization
   server, the LLM gateway, the mock tool server and the MCP gateway, each started
   with its documented command, and the health checks.
2. The broker, started with the command in `README-mcp.md`, with the owner signing
   in to Keycloak as the synthetic user on the first attempt. It ended with exit
   code 0 and:

```text
MCP tools: mcp__lab__lab_echo
MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}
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
broker event=mcp_gateway_response
broker event=mcp_request_relayed
broker event=gateway_response
broker event=invocation_succeeded
```

The MCP gateway:

```text
mcp_gateway event=dpop_nonce_required
mcp_gateway event=discovered subject=synthetic-gateway-subject-01
mcp_gateway event=tools_listed subject=synthetic-gateway-subject-01
mcp_gateway event=tool_called subject=synthetic-gateway-subject-01 tool=lab_echo
```

The LLM gateway logged two successful calls, the request that got the tool call
and the one that carried the result. The authorization server logged two
successful exchanges from the one sign-in. Afterwards every service was stopped,
Keycloak removed, and the run's keys and the clone deleted with the documented
cleanup blocks.

Not run live: the test client (`lab_invoke.py`), a user whose rules hide
`lab_echo`, a refused call, and anything with the hardware signer. The hidden-tool
and refused-call replies are covered by offline tests only.

## Checks shown to be tested

Each change was made to `components/broker/broker.py` on its own, the `broker`
suite run, and the file restored. All twelve were caught. The first nine were
tried before verification; the verifier then found three that no test caught,
tests were added, and all twelve were run again on the final code.

- *The message handling.* Two inline system messages allowed; the content's type
  not checked; the content's text not checked; missing content allowed; the other
  messages dropped as before the change; the size limit on the rewritten body
  removed (verifier); a top-level `system` of the wrong type accepted (verifier).
- *The launch.* The permission option dropped; widened to every MCP server
  (`mcp__*`); replaced by skipping permissions altogether; a second permission
  option added under its other spelling, `--allowed-tools` (verifier); the option
  passed outside MCP mode.

## Verification

An independent verifier agent ran all seven suites, both forms of the offline
check with the real Claude Code, 22 unusual requests against the mock model, 19
against `mock_compatible_body`, and 11 changes of its own to the code. It found no
way past the broker's boundary and no false statement in the new documentation.
It did find the following, all acted on:

1. *A refused tool call was printed as `MOCK_TOOL_OK`.* With the permission option
   removed, the reply read "OK" and carried Claude Code's refusal. The mock now
   says `MOCK_TOOL_FAILED`.
2. *Two request shapes made the mock answer 500:* a tool result whose text was not
   a string, and one with text that cannot be encoded. Both now get a whole reply.
3. *Changes no test caught:* the three listed above, and a tool call in a stream
   with no identifier. Tests added for all four. A fifth, the same identifier on
   every call, is harmless in the lab and left untested.

What held up under its checks: the relaxed message handling passes on nothing the
broker did not already pass on unchanged when no system message was present; with
built-in tools off and one server in the configuration file, the permission rule
covers exactly the tools the MCP gateway shows the user; Claude Code still
receives only the session secret.

Left as it is, and filed in the backlog: when a tool call fails, the broker
prints the mock's `MOCK_TOOL_FAILED` reply but still exits with code 0, because
Claude Code itself reports success.

Not verified by anyone: that the Mermaid diagrams render on GitHub.
