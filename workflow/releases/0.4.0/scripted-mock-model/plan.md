# Plan: scripted-mock-model

Consumes: [spec.md](spec.md)

**Design summary.**

*Mock model.* One new function, `scripted_reply(request)` in
`components/mock-llm/app/main.py`, reads the request and returns one of two
shapes: a text, or a tool name. It looks at the last message for a `tool_result`
block first, then at `tools` for a name that is `lab_echo` or ends in
`__lab_echo`, and otherwise returns today's text. The JSON route and
`stream_mock_response` both take that decision and render it. `models.py` gains a
tool call block and the stop reason `tool_use`. The mock stores nothing.

*Broker, message handling.* In `mock_compatible_body` the two conditions that fix
the list at two messages are removed. What stays: exactly one message with the
role `system`, its content is text, and the size limit. Every other message is
passed on in order.

*Broker, launch.* In MCP mode only, `launch` adds `--allowedTools mcp__lab` to
Claude Code's options. `--tools ""`, the configuration file and the secret
handling are unchanged.

Alternatives that lost: an opt-in setting on the mock (an extra step in the lab
flow for no gain); naming the exact tool in the broker (puts a tool name where
only the MCP gateway should know them); bypassing Claude Code's permissions
(wider than needed). No structural choice, so no decision record.

Plan approval is needed: `launch` and `mock_compatible_body` are part of the
broker's local boundary.

**Units.**

| # | Unit | Check | Status |
|---|------|-------|--------|
| 0 | Diagrams of how a tool call works, in `docs/concepts/claude-code-to-tool-server.md`, asked for by the owner | Documentation check passes | **done** |
| 1 | Mock model: `scripted_reply`, the tool call as JSON and as a stream, tests for the three replies | `mock-llm` suite and linter pass | **done** |
| 2 | Broker: one inline system message at any conversation length; `--allowedTools mcp__lab` in MCP mode only; tests for both | `broker` and `gateway` suites pass | **done** |
| 3 | `manual_claude_check.py --mcp` expects the tool call and the new reply | Both forms of the check pass with the real Claude Code | **done** |
| 4 | Show the changed broker checks are tested: allow two inline system messages; allow non-text content; drop the option; widen it beyond `lab`; pass it outside MCP mode. Each on its own, see a test fail, restore | Results listed in `outcome.md` | **done** |
| 5 | Documentation: the three READMEs, root `README.md` limitation removed, capability map | Documentation check passes | **done** |
| 6 | All seven suites and the linter; the `broker` suite on Linux with Python 3.12, because `launch` starts a process; the verifier agent | All pass; findings acted on or filed | **done** |
| 7 | Live lab run from a fresh clone under the home folder, the owner signing in | The two lines in the spec, and `tool_called` in the MCP gateway's log | **done** |
| 8 | Outcome record, roadmap row to shipped, pull request | Every CI job green; merge on the owner's word | **done** |

**Risks.**

- Claude Code sends requests the probe did not see, for example a second system
  message in a longer conversation. Signal: unit 3 fails with
  `unsupported_inline_system_message` in the broker's log.
- The live gateway treats the tool call stream differently from the in-process
  one. The probe went through the real gateway code, so this is unlikely; the
  signal is unit 7.
- A Claude Code update changes the permission option or the request format. The
  existing pitfall covers it: rerun `manual_claude_check.py --mcp` after an update.
