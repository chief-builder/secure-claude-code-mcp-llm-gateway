# Outcome: real-model-tool-call

Release: 0.9.0 · Roadmap line: `real-model-tool-call` · A feature and a live run

Spec: [spec.md](spec.md) and plan: [plan.md](plan.md), both approved by the owner
on 2026-12-07.

**Status: done.** The code merged in pull request 69, and the live run happened
on 2026-12-07. Part one is offline proof; part two is what was seen live.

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

## Part two: the live run (2026-12-07)

A model on Amazon Bedrock, Claude Haiku 4.5 through the `us.` inference profile
in `us-east-1`, was shown the lab's tools, chose `lab_echo`, and Claude Code on
the Mac called it through the broker and the MCP gateway on the AWS host. It was
done for both users. Everything below was live unless it says otherwise.

### How it was run

- From a fresh clone of `main` under the home folder, following
  `deploy/aws/README.md`. Each block was picked by its text. The owner ran every
  `aws` command from three short scripts built from those blocks (pre-checks,
  create the stack, delete the stack) as the lab's own AWS user. Before the run
  the owner confirmed in the Bedrock console that the account may use the model.
- The host cloned commit `c645289` (pull request 69). Its SSH fingerprint matched
  the one AWS recorded, the tunnels opened, the four health checks answered, and
  `use-bedrock.sh tool-use ...` ended with `with tool use` and `the gateway is up
  with the Bedrock backend`.

### What the first probe found

The first `lab_invoke.py --dpop --tool-check` printed `tool_check_failed: a
request did not complete`. The gateway's log had a `bedrock event=response` line
with Bedrock's request ID and then `gateway event=bedrock_rejected`: Bedrock had
answered and the adapter had refused the answer. The log gives no reason.

To see why, the owner ran a script on the host, as the gateway's user, that made
the probe's two requests once and printed only the shape of the replies: member
names, value types, text lengths, the stop reason and the tool's name. It showed
a member `type` with the value `tool_use` inside every tool call, next to the ID,
the name and the input, in the ordinary reply and at the start of the streamed
call. The Bedrock library (botocore 1.44.6) lists only `server_tool_use` for that
member, so the adapter, which allowed exactly the members it knew, refused it.
Nothing else in the two replies was refused.

### The one change made to the adapter because of the run

Pull request 70, merged by the owner during the run: `tool_call` in
`components/gateway/bedrock.py` accepts `type` only with the exact value
`tool_use` and passes nothing of it on. Any other value and any other extra
member are refused as before. The stand-in stream now carries the mark as the
live one does; rules P-TOOLREPLY-1 and P-TOOLREPLY-2 and the concept page say so.

- Offline checks: gateway suite 572 passed; broker suite 157 passed with 15
  skipped; the linter and the docs check; `manual_claude_check.py --bedrock-mcp`
  with the real Claude Code; 12 CI lines passed.
- Shown able to fail, all caught: `M-TOOLREPLY-1t` (the value is not checked),
  `1u` and `2r` (the mark is refused again), `1v` and `1w` (any letter case, any
  ending), and the reworded `1d` (any extra member allowed). `1d` survived at
  first because its only test used the key `type`; an extra-key case now catches
  it. The full mutant list was not rerun.
- Its verifier: "holds with caveats". Nothing of `type` reaches the caller, and
  every other value it tried is refused.

| # | Finding | Answer |
| --- | --- | --- |
| 1 | A looser comparison (any letter case, spaces, any ending such as `mcp_tool_use`) passed both suites | Fixed: near misses are refused by example in the ordinary reply, the stream's start and the property test, with two mutants |
| 2 | The property tests for a stream judge only streams that are accepted, so the refusal of a wrong `type` or an extra member at a call's start rests on example tests | Accepted as it is; more example cases were added. The gap is older than this change |

Then, as the host's administrator, the host's clone was moved to the merged
commit `dc36973` and the gateway alone was restarted. Nothing else on the host
changed.

### The five steps of the spec, after the fix

| Step | What ran | Result |
| --- | --- | --- |
| 1 | `lab_invoke.py --dpop --tool-check` | Exit code 0. `plain: stop_reason=tool_use tool=lab_echo input_holds_the_word=True`, the same for `streamed`, then `tool_check_succeeded` |
| 2 | The broker in MCP mode with `--text-only --model lab-claude-text`, as `synthetic-employee` | Exit code 0. `MCP tools: mcp__lab__lab_echo`, then the model's words: "The tool returned: `LAB_TOOL_CALL`". Two model requests and one relayed tool call |
| 3 | The same as `synthetic-analyst` | Exit code 0. `MCP tools: mcp__lab__lab_add, mcp__lab__lab_echo`; the model chose `lab_echo` and answered with `LAB_TOOL_CALL` |
| 4 | The broker without `--mcp-gateway-ca` | Exit code 0, one model request and a reply. The fixed prompt was written for the mock model, so the model asked what "the synthetic lab response" meant |
| 5 | The host's logs, read as its administrator | The MCP gateway's log has three `tool_called` lines with `tool=lab_echo`: two for `synthetic-gateway-subject-01` and one for `synthetic-gateway-subject-02`. The gateway's log has a `bedrock event=response` line with Bedrock's request ID for every model request: one for the refused probe, two for the second probe, two for each MCP run and one for the text run |

Step 2 ran twice. The first attempt at step 3 signed in as the first user without
asking, because the browser still held that session, and succeeded as that user;
that is the first user's second `tool_called` line. The owner then signed out at
Keycloak's logout address and step 3 ran as the analyst. The README now says to
sign out first.

Afterwards the owner deleted the stack, and each of the nothing-left checks
printed nothing. The session's keys and the clone were removed from the Mac.

### Not met, and so not proven

- A tool call cut off by the 128-token limit, a block for thinking or citations,
  and two tool calls in one live reply. The adapter's handling of these is proven
  offline only.
- Any model other than Claude Haiku 4.5.
- A live refusal by the MCP gateway of a tool the user is not allowed: the model
  was only shown tools the user may call.
- Claude Code printed `[claude-code:unrecognized_model]` for the name
  `lab-claude-text` in every run. It did not affect the result.

### Decided on the owner's behalf, or by the owner during the run

- The owner ran the script that printed the shape of Bedrock's reply. Claude
  tried to run it first and the permission check refused a call to Bedrock made
  outside the gateway; it was not worked around.
- Updating the host's clone and restarting the gateway was done by Claude as the
  host's administrator, as the approved plan said for this case.
- Filed on the backlog: a reason in the `bedrock_rejected` log line, so the next
  refusal of a live reply explains itself without a script on the host.
