# Spec: bedrock-tool-use

Consumes: [intent.md](intent.md)
Status: **approved** by the owner on 2026-12-07. Four points were tightened afterwards on the verifier's evidence; they are marked "after approval" below and listed in [outcome.md](outcome.md).

**What was looked at first.** Bedrock's shapes for tools were read from the service
description that ships with the installed `botocore` 1.44.6. What Claude Code sends
was captured on 2026-12-07 by running the real program (the version installed on
this Mac) in MCP mode with the text-only settings against the mock model:

- `tools` holds two entries: `DeferredToolPlaceholder`, marked `"defer_loading":
  true`, and `mcp__lab__lab_echo`. Each has `name`, `description` and `input_schema`.
- No `tool_choice` is sent.
- After the tool ran, the conversation holds an assistant message with one
  `tool_use` block (`id`, `name`, `input`) and a user message with one `tool_result`
  block (`tool_use_id`, and `content` as a string).
- `max_tokens` is 128, and the call for `lab_echo` fits in it.

**Behavior.**

*A route opts in.* A route may list a fifth capability, `tool_use`, beside the four
it must have. Without it, the route behaves exactly as today: a request with a
non-empty `tools` list, or with a tool block in a message, gets a 400.

*Requests, on a route with `tool_use`.*

- `tools` is a list of at most 16 entries. An entry is an object with `name`,
  `input_schema`, an optional `description` and an optional `defer_loading`; any
  other key is refused. `name` is 1 to 64 letters, digits, `_` or `-`, and no two
  entries share one. `description`, if present, is a non-empty string.
  `input_schema` is an object whose `type` is `"object"`.
- An entry with `"defer_loading": true` is left out of what is sent to Bedrock. On
  the Anthropic API such a tool is hidden from the model until it is searched for,
  and Bedrock Converse has no such idea, so hiding it for good is the nearest
  meaning. If every entry is left out, the request is sent as a text request.
- `tool_choice` may be absent or `{"type": "auto"}`. Anything else is refused.
- An assistant message may hold `tool_use` blocks (`type`, `id`, `name`, `input`,
  where `input` is an object) beside text blocks. A user message may hold
  `tool_result` blocks beside text blocks: `type`, `tool_use_id`, `content`, and an
  optional `is_error` that must be true or false. `content` is a non-empty string or
  a non-empty list of text blocks. An `id` or `tool_use_id` is 1 to 64 letters,
  digits, `_`, `-`, `.` or `:` — the form Bedrock gives its own IDs (after
  approval; the first draft left out `.` and `:`).
- A request with tools that holds a number too large to send, or is nested too
  deep to write out, is refused (after approval).
- A tool block in a message is refused unless the request also offers at least one
  tool that is sent on. A `tool_use` block that names a tool not sent on is refused.
- Everything refused is a 400, as today, and nothing is sent to Bedrock.
- What is sent: `toolConfig.tools` with one `toolSpec` per tool (`name`,
  `description` if given, `inputSchema.json`), no `toolChoice`; `toolUse` blocks
  (`toolUseId`, `name`, `input`); `toolResult` blocks (`toolUseId`, `content` as
  text blocks, `status` `"error"` when `is_error` is true, otherwise `"success"`).

*Replies, on a request that sent tools.*

- An ordinary reply may hold `toolUse` blocks beside text blocks. Each becomes a
  `tool_use` block with the same ID, name and input.
- A streamed reply may start a tool block (`contentBlockStart` whose `start` holds
  `toolUse` with an ID and a name) and send its input in pieces. The adapter keeps
  the pieces until the block ends, checks that together they are one JSON object,
  and sends it on as `content_block_start` (type `tool_use`, empty input), one
  `content_block_delta` (type `input_json_delta`) and `content_block_stop`. A block
  with no input pieces is the empty object.
- The stop reason `tool_use` is passed on, and is accepted only when the reply holds
  at least one tool call. A reply that holds a tool call is accepted only with
  that stop reason (after approval): a call beside `max_tokens` may have been cut
  off, and in a stream it would otherwise arrive as a whole call with empty input.
- The pieces kept for one call are limited to 1 MB, counting one for each piece
  (after approval), so empty pieces cannot be kept without end.
- A caller who leaves while pieces are being kept stops the reading of the reply
  at the next event (after approval).
- Refused with a 502 for an ordinary reply, or a broken stream for a streamed one,
  as today for any reply the adapter does not understand: a tool call in a reply to
  a request that sent no tools; a tool name that was not sent; an ID or name of the
  wrong form; input that is not an object, or pieces that do not make one; a stop
  reason of `tool_use` with no tool call, or a tool call with another stop reason; any block kind other than text and tool
  use; and Bedrock's other stop reasons, `malformed_tool_use` among them.
- The 1 MB limit on a reply and the one-request-at-a-time rule are unchanged.

*Logs.* Unchanged. No tool name, argument or result is logged by the adapter.

**Scope.**

- `prepare`, `output_blocks`, `stream_events`, `validate_routes` and the stop-reason
  table in `components/gateway/bedrock.py`, and the call in the worker that passes
  the offered tool names to the reply checks.
- Example tests in `components/gateway/tests/test_bedrock.py`; property rules for
  the new translation and their deliberate mistakes, by the `verify-properties`
  skill, each shown able to fail.
- A third mode of `components/gateway/manual_claude_check.py`: the real Claude Code
  in MCP mode against the Bedrock adapter with a stand-in Bedrock client that
  answers with a tool call and then with text. The broker's `launch` already accepts
  the text-only settings together with MCP; only its command line refuses the pair,
  and that is left alone here.
- Documents: the gateway's README (the route capability and the Limits list), the
  root `README.md` Known limitations, the example routes file's description, a
  Mermaid diagram under `docs/concepts/` of how a tool call is translated each way,
  the product file's capability map, and the roadmap row.

**Non-goals.**

- A live call to Bedrock, and letting the broker's command line combine `--text-only`
  with MCP mode. Both belong to `real-model-tool-call`; the second is on the
  broker's local side and its plan needs approval.
- `tool_choice` that forces a tool, images or documents in a tool's result, and
  prompt caching marks on tools. Refused with a 400.
- Tools that the Anthropic API defines itself and a request asks for by a `type`,
  such as web search or code execution. Refused with a 400: Claude Code does not
  send them in the lab and Bedrock Converse has no form for them. MCP tools are not
  this kind; they reach the model as ordinary tools with a name and a schema.
- Claude Code's own tools, such as Bash and Read. They are ordinary tools too, but
  the broker starts Claude Code with all of them turned off, and that stays.
- Checking that every `tool_result` answers a `tool_use` in the message before it.
  Bedrock checks this itself, and a wrong order comes back as a 502. Accepted risk:
  Claude Code builds the order correctly.
- A tool's result with empty content. Refused with a 400. Accepted risk: the lab's
  tools always return text.
- Raising the 128-token limit on a reply. A tool call cut off by the limit comes
  with the stop reason `max_tokens` and is refused.
- Checking a tool's input against the tool's `input_schema`. The tool server and
  the MCP gateway judge the call; the adapter only carries it.

**Other requirements.**

- No new dependency.
- A change to accepted protocol behavior is normally followed by a live lab run.
  Here the mock-model path does not use this file, and the Bedrock path's live run
  is `real-model-tool-call`; this task's record says so and claims offline proof only.
- Independent verifier pass before the pull request, answered in the task's record.

**Acceptance criteria.**

- [ ] A route without `tool_use` refuses a request with a non-empty `tools` list and
      a request with a tool block in a message, with a 400 and no call to Bedrock;
      every test that exists today passes unchanged.
- [ ] On a route with `tool_use`, the request captured from Claude Code (both the
      first and the one carrying the tool's result) is accepted, and what is sent
      to the stand-in Bedrock client matches the shapes above; the deferred entry is
      not in it.
- [ ] Each refusal listed under Requests has a test that gets a 400 and sees no call
      to Bedrock.
- [ ] An ordinary reply and a streamed reply that hold a tool call come out as the
      Anthropic forms above, with stop reason `tool_use`; a streamed input sent in
      several pieces comes out as one piece that is a JSON object.
- [ ] Each refusal listed under Replies has a test.
- [ ] Property rules cover the request translation and both reply forms, and every
      deliberate mistake in the mutant list for them is caught.
- [ ] `uv run python manual_claude_check.py --bedrock-mcp` in `components/gateway`
      passes with the real Claude Code: it lists the one allowed tool, calls it
      through the MCP gateway and prints the result, and the stand-in Bedrock client
      saw two calls, the second holding the tool's result.
- [ ] All seven suites, the linter and the docs check pass, on this Mac and in a
      `python:3.12-slim` container.

**Open questions.** None that block. Three choices for the owner are in the
approval request: the route opt-in, leaving out deferred tools, and keeping a
streamed tool input until it is whole.
