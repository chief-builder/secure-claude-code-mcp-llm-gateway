# Outcome: real-model-tool-call

Release: 0.9.0 · Roadmap line: `real-model-tool-call` · A feature and a live run

Spec: [spec.md](spec.md) and plan: [plan.md](plan.md), both approved by the owner
on 2026-12-07.

**Status: the code is done; the live run has not happened yet.** This file is
finished after the run. Nothing here claims a live call to Bedrock.

## Part one: what makes the run possible (2026-12-07)

- **Broker.** `--mcp-gateway-ca` may be given with `--text-only`; the two lines
  that refused the pair are gone. In MCP mode the fixed prompt is one a tool can
  answer and names no tool. Nothing else on the broker's local side changed: the
  verifier ran `launch` from `main` and from this branch for all four
  combinations of the two options, and what Claude Code is started with differs
  only in the prompt, and only in MCP mode.
- **Host.** `deploy/aws/use-bedrock.sh tool-use ...` writes a route that lists
  `tool_use`; without the word the route is text-only as before.
- **Probe.** `lab_invoke.py --dpop --tool-check` asks the model for a tool call
  twice, as an ordinary request and as a stream, and prints only words from
  fixed lists: the stop reason, `lab_echo` or `another`, and whether the input
  holds the word.
- **Procedure.** `deploy/aws/README.md`, section "A tool call by a real model".

### How it was shown

- Suites on this Mac (Python 3.14): 27; 28; 34 with 13 skipped; 251; gateway
  553; broker 157 with 15 skipped; tools 185. The linter, the docs check and
  `shellcheck` pass.
- Suites on Linux (`python:3.12-slim`), run before the verifier's fixes to the
  probe: 27; 28; 34 with 13 skipped; 251; gateway 542 with 1 skipped; broker 157
  with 15 skipped; tools 185. The fixes after it changed `lab_invoke.py`, its
  tests and documents only; CI runs both Python versions on them.
- `bash deploy/aws/rehearse.sh`: passed, 675 checks, up from 667. The four new
  ones run in both of its passes: without the word the route is text-only; with
  it the switch is accepted, the route lists `tool_use`, and the file still
  belongs to the gateway's user alone. The gateway then starts from that route.
- `manual_claude_check.py` with the real Claude Code 2.1.337, in all three
  modes: passed. The Bedrock MCP mode now checks that Claude Code sent the new
  prompt, and the tool returns `LAB_TOOL_CALL`.
- Shown able to fail: the test for the pair fails on `main`'s broker, where the
  pair is refused. Seven deliberate mistakes in the probe were each caught by
  its tests. No security check was added, so no mutant list changed.

### The independent verifier

Verdict: "holds with caveats". It could not break the broker's local boundary.

| # | Finding | Answer |
| --- | --- | --- |
| 1 | The probe's reading of a streamed reply mixed the input of every tool call into the first, so a reply with two calls would fail the probe although the adapter carried it correctly | Fixed. Only the first call's block is read. Tests for two calls in both forms, each way round |
| 2 | The broker's README still said no model in the lab chooses a tool | Fixed |
| 3 | The spec's step 4, the ordinary text run on the same route, had no command in the README | Fixed: a sentence under the MCP command says what leaving `--mcp-gateway-ca` out does |
| 4 | "The next section changes both" was wrong about the model name | Fixed |
| 5 | Six of its mutants in the probe survived; two belong to finding 1, and two more cannot change an answer | Fixed for the word inside a longer text, text after the call, and the limit on kept pieces. Not done: a test that the probe's output is flushed at once; it would need a slow stand-in to show |
| 6 | The probe printed the stop reason as the reply gave it | Fixed for the tool check: a stop reason outside a fixed list prints as `another`. The older stop-sequence check prints it as before; the gateway takes stop reasons from a fixed table |
| 7 | A reply nested too deep to read ended the probe with a traceback | Fixed: it is reported as a request that did not complete |
| 8 | The spec said the stand-in "echoes the word from the prompt"; it calls the tool with a fixed word | The spec's sentence was corrected. The check does compare the prompt Claude Code sent with the broker's |

The fixes were not sent back to the verifier.

## Part two: the live run

Not yet run.
