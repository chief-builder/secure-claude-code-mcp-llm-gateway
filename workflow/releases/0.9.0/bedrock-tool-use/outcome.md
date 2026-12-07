# Outcome: bedrock-tool-use

Release: 0.9.0 · Roadmap line: `bedrock-tool-use` · A feature · Written 2026-12-07

Spec: [spec.md](spec.md), approved by the owner on 2026-12-07. Plan:
[plan.md](plan.md); plan approval was not needed and the plan says why.

## What was built

The Bedrock adapter, `components/gateway/bedrock.py`, carries tool definitions,
tool calls and text results between the Anthropic Messages form and Bedrock
Converse, on a route whose `capabilities` list `tool_use`. Any other route
refuses tools exactly as before. The translation and every refusal are shown in
[A tool call through the Bedrock adapter](../../../../docs/concepts/tool-call-on-bedrock.md).

All of it is proven offline. No live call to Bedrock was made; that is the next
task, `real-model-tool-call`.

## Decided on the owner's behalf, after the spec was approved

Each tightens the spec on the verifier's evidence. None loosens it.

- **A call is passed on only with the stop reason `tool_use`.** The spec checked
  only the other direction. A streamed call cut off by the 128-token limit
  before its first input piece would have arrived as a whole call with empty
  input and the stop reason `max_tokens`.
- **An ID may hold `.` and `:`.** The spec gave IDs the form of a tool's name.
  The installed `botocore` gives Bedrock's IDs a wider form, and a reply with
  such an ID would have been refused.
- **A request with tools that holds a number too large to send, such as
  `1e999`, or is nested too deep to write out, is refused with a 400.** Before
  tool use, no number of the caller's reached Bedrock unchecked.
- **Kept pieces are limited by their number as well as their size, and a caller
  who leaves while pieces are kept stops the reading.** See findings 1 and 2.

## How it was shown

- **The real Claude Code**, version 2.1.337: `uv run python
  manual_claude_check.py --bedrock-mcp` in `components/gateway` passes. Claude
  Code lists the one allowed tool, calls it through the broker and the MCP
  gateway, and prints the result, while a stand-in plays Bedrock. The stand-in
  saw two requests, each offering one tool, the second holding the tool's
  result. The two older modes pass as well.
- **Suites on this Mac** (Python 3.14): gateway 518 passed, up from 362. The
  linter and the docs check pass.
- **Suites on Linux** (`python:3.12-slim`): 27; 28; 34 with 13 skipped; 251;
  gateway 516 with 2 skipped; 156 with 15 skipped; tools 185. The run was made
  one test change before the last commit; the gateway count there is from
  before that change. Skips: the 13 live Keycloak tests, the 15 hardware signer
  tests, one older test that depends on the Python version, and one new one,
  below.
- **Rules.** Four new rules in `workflow/verification/properties/rules.md`,
  P-TOOLS-1, P-TOOLS-2, P-TOOLREPLY-1 and P-TOOLREPLY-2, committed before their
  tests. Rule P-TOOLS-2 and the two reply rules were reworded twice afterwards:
  once to say what the first wording left out (the form of a tool entry,
  `tool_choice`, that a call or a result needs a tool sent on), and once for
  the four decisions above.
- **Deliberate mistakes.** 62 new mutants for these rules. The first full run
  caught 185 of 190: two new ones survived and two tests were strengthened;
  three older ones pointed at lines this task reworded and were repaired. After
  the verifier's fixes the full run caught 202 of 203; the one left was an
  entry pointing at a reworded line, repaired and caught. One more was added
  and caught. The list holds 204 and every one has been caught, though not in a
  single run.
- **One refusal is proven on one Python only.** "Nested too deep to write out"
  is exercised on Python 3.14 on this Mac. On Python 3.12 nothing the reader
  accepts is too deep to write, and the test skips.

## The independent verifier

Verdict: "holds with caveats". It put 1,558 odd requests through the adapter on
both kinds of route: every answer was 200 or 400, and no 400 came with a call to
Bedrock. It compared `prepare` with the one on `main` on 200,000 bodies on a
route without `tool_use`: no difference. Every wrong reply it built was a 502
with the capacity lock released. Eleven of its fourteen mutants were caught.

| # | Finding | Answer |
| --- | --- | --- |
| 1 | A caller who leaves while a tool call's input is kept does not stop the worker, and the one-at-a-time lock stays held until Bedrock stops sending: 7.7 seconds in its probe | Fixed. The worker now looks for a caller who has left at every event it reads. A test has a stand-in send empty pieces without end and expects the lock free within two seconds. A stalled Bedrock still holds the lock until the read timeout, as on `main` |
| 2 | The number of kept pieces had no limit, and the size check added the whole list up at every piece: 80,000 one-character pieces took 22.7 seconds | Fixed. A running count, one for each piece plus its length, limited to 1 MB. Tested with a lowered limit |
| 3 | The concept page said a cut-off call never reaches Claude Code as a call. It could: see the first decision above | Fixed in the code, so that the sentence is true, and the page now says why |
| 4 | The ID form was narrower than Bedrock's, and the comment said otherwise | Fixed: second decision above |
| 5 | Three of its mutants survived: the early size limit; a block that starts as an image or a tool's result and then carries text; the limit of 16 counted over tools not deferred only | Fixed. A test for each, and each mistake is in the mutant list |
| 6 | Documents named in the spec's scope were not updated: the product file, the paragraph on the example routes file, two unqualified "text only" statements, the roadmap row, the plan's statuses, and no record of the Linux run | Fixed, all of them. This file is the record |
| 7 | Strictness a live Bedrock could trip: a `type` member inside a call; a cut-off call, now a refusal; blocks for thinking or citations | Not changed. Carried to `real-model-tool-call` on the roadmap, to be loosened only on what the live run shows |
| 8 | A number too large to send, in a schema or a call's input, was passed to Bedrock | Fixed: third decision above |
| 9 | Not new: an event whose name is not text is refused by the worker's general handler; a body with a repeated field sent straight to the adapter raises an error the adapter does not catch, and the gateway's reader refuses it first; two calls with one ID in a reply are passed on | Not changed. The second is on the backlog since 0.8.0. The third is Claude Code's to handle; the spec does not ask for it |

## Not covered

- Any live call to Bedrock. What Bedrock really sends for a tool call is taken
  from `botocore`'s description, not seen.
- Starting MCP mode with the Bedrock backend from the broker's command line,
  which still refuses the pair. The offline check calls the broker's `launch`
  directly.
- The fixes for findings 1 to 5 and 8 were not sent back to the verifier. They
  are covered by tests and mutants written here.
