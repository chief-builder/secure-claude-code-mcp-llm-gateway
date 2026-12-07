# Spec: real-model-tool-call

Consumes: [intent.md](intent.md)
Status: **approved** by the owner on 2026-12-07

**Behavior.**

*The broker.*

- `--mcp-gateway-ca` may be given together with `--text-only`. Today the command
  line refuses the pair. Nothing else about either option changes: `--text-only`
  still sets the same seven settings for Claude Code (128 output tokens, no
  thinking, no retries, no prompt caching and so on), and MCP mode still starts
  Claude Code with its own tools off and only this broker's MCP server allowed.
  The broker's `launch` function already accepts the pair; the offline check of
  `bedrock-tool-use` used it.
- In MCP mode the broker's fixed prompt becomes one that a tool can answer:
  `Echo the text LAB_TOOL_CALL with a tool you have been given, then reply with
  what the tool returned.` It names no tool. Without MCP mode the prompt stays
  `Reply with the synthetic lab response.` The mock model does not read the
  prompt, so its output is unchanged.
- No option to pass a prompt in. The broker stays a harness with fixed prompts.

*The host's switch to Bedrock.*

- `deploy/aws/use-bedrock.sh` takes an optional first word, `tool-use`. With it
  the route it writes lists the capability `tool_use`. Without it the route is
  text-only, as today.

*A live probe for both reply forms.*

- `components/gateway/lab_invoke.py` gains `--tool-check`, beside
  `--stop-sequence-check` and under the same conditions (`--dpop`, not with
  `--mcp`). It offers the model one tool, `lab_echo`, asks it to echo a word, and
  does so twice: once as an ordinary request and once as a stream. For each it
  prints the stop reason, the tool's name, whether the input is an object that
  holds the word, and then `tool_check_succeeded` or `tool_check_failed`. It
  calls no tool. Claude Code only ever streams, so this is how the ordinary form
  is seen live.

*The live run.* One AWS host from `deploy/aws`, created from the commit `main`
points at once the changes above are merged, switched to Bedrock with `tool-use`,
with Claude Haiku 4.5 through the `us.` inference profile as in earlier runs.

1. The probe: `lab_invoke.py --dpop --tool-check`.
2. The broker in MCP mode with `--text-only --model lab-claude-text`, signed in
   as `synthetic-employee`, who is allowed `lab_echo` only.
3. The same as `synthetic-analyst`, who is allowed `lab_echo` and `lab_add`, so
   that the model has two tools to choose from.
4. The broker's ordinary text run, without MCP mode, to show the text path still
   works on the same route.
5. The host's logs, read as its administrator: the MCP gateway's `tool_called`
   lines with the user and the tool, and the gateway's `bedrock event=response`
   lines with Bedrock's request IDs.

If Bedrock sends something the adapter refuses, the run stops there. The refusal
and what was sent are recorded, the adapter is changed with a test and a mutant,
the change is merged, and the host takes the new commit before the run goes on.
Each such change is listed for the owner in the outcome.

**Scope.**

- `components/broker/broker.py`: the command line's refusal and the prompt.
- `deploy/aws/use-bedrock.sh` and its rehearsal checks.
- `components/gateway/lab_invoke.py`: the probe.
- `components/gateway/manual_claude_check.py`: the Bedrock MCP mode expects the
  new prompt's flow and still passes; the stand-in calls the tool with the word
  the prompt names.
- Tests for each, the offline Claude Code checks, the host rehearsal.
- Documents: `deploy/aws/README.md` (the optional Bedrock section gains the tool
  run), the broker's and gateway's READMEs, the root `README.md` Known
  limitations ("The MCP tool call is scripted" changes), the concept page
  `docs/concepts/tool-call-on-bedrock.md` (what the live run showed), the
  product file and the roadmap.
- The live run and its record.

**Non-goals.**

- Raising the 128-token limit, or more than one route.
- A prompt the user can choose, or an interactive session.
- A tool that does something. The tools stay `lab_echo` and `lab_add`.
- A model other than the one earlier live runs used.
- Showing a refused tool call with a real model. The mock path already shows it,
  and a real model cannot be made to ask for a tool it was never shown.
- Requiring the model to pick a particular tool in step 3. What it picks is
  recorded; the run passes if the tool it calls runs and its result comes back.

**Other requirements.**

- The broker's command line is on the broker's local side, so the plan needs the
  owner's approval before any code changes.
- The owner runs every `aws` command, from short scripts Claude assembles from
  the README's blocks by their text.
- No token, key, prompt content or tool argument in any log or record. The words
  in the prompt and the tool's result are synthetic and may be quoted.
- Independent verifier pass on the code before its pull request.

**Acceptance criteria.**

- [x] The broker starts with `--text-only` and `--mcp-gateway-ca` together; a
      test shows the pair reaches `launch` with both set.
- [x] `manual_claude_check.py` passes in all three modes with the real Claude
      Code.
- [x] `use-bedrock.sh tool-use ...` writes a route with `tool_use` and without
      the word a route without it; the host rehearsal checks both and passes.
- [x] `lab_invoke.py --tool-check` has offline tests for a pass and for each way
      it can fail, and refuses the option combinations it does not allow.
- [x] All suites, the linter, the docs check and `shellcheck` pass, here and in a
      `python:3.12-slim` container.
- [x] Live, step 1: `tool_check_succeeded`, with stop reason `tool_use` for both
      forms.
- [x] Live, steps 2 and 3: exit code 0; the broker prints the tools the user is
      allowed, and a reply that holds `LAB_TOOL_CALL`; the host's MCP gateway log
      has a `tool_called` line for that user; the gateway log has a Bedrock
      request ID for each model request.
- [x] Live, step 4: exit code 0 and a reply.
- [x] The stack is deleted and the nothing-left checks print nothing.
- [x] The outcome lists every change made to the adapter because of the live
      run, or says there was none.

**Open questions.** None that block. The choices for the owner are in the
approval request.
