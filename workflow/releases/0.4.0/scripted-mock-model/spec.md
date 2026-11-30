# Spec: scripted-mock-model

Consumes: [intent.md](intent.md)
Status: **approved** (2026-11-29)

**What a probe showed.** A throwaway script ran the real Claude Code 2.1.332
through the broker, both gateways, a scripted stand-in for the mock model and the
mock tool server, in one process. Three things are needed for a tool call, and with
all three the call went through and the MCP gateway logged `tool_called`:

1. The model must ask for the tool. The mock model never does.
2. Claude Code must be allowed to call it. Without a permission option it refuses
   the call itself, because nobody is there to approve it.
3. The broker must accept the follow-up request. Claude Code puts one system
   message inside the list of messages. The broker moves it to where the mock model
   expects it, but only when the list is exactly that message and one user message.
   The follow-up has four messages, and the broker answers 400.

**Behavior.**

*The mock model.* It still checks the credential first. Then, for a request that
passes:

- If the last message carries a tool result, it replies with the text
  `MOCK_TOOL_OK — lab_echo returned: ` followed by the result's text, and ends the
  turn. If the result is marked as an error, as when Claude Code or the MCP gateway
  refused the call, the text is `MOCK_TOOL_FAILED — lab_echo did not run: ` and the
  error. (Added after verification on 2026-11-29: a refused call was being printed
  as `MOCK_TOOL_OK`.)
- Otherwise, if the request offers a tool whose name is `lab_echo` or ends in
  `__lab_echo` (Claude Code names it `mcp__lab__lab_echo`), it replies with one
  tool call: that tool, with the argument `text` set to `MOCK_TOOL_CALL`, and the
  stop reason `tool_use`.
- Otherwise it replies `MOCK_OK — Local inference working`, as today.

This holds for a JSON reply and for an event stream. A request that offers no such
tool gets exactly today's reply, so the quickstart and every flow outside MCP mode
are unchanged. The mock keeps no memory between requests: the conversation it is
sent decides the reply, which is what makes it ask once and not again.

*The broker, launching Claude Code in MCP mode.* It adds one option that lets
Claude Code call the tools of the broker's own MCP server, named `lab`, without
asking. Built-in tools stay off, and outside MCP mode nothing changes. Which tools
exist on that server is still decided by the MCP gateway for the signed-in user.

*The broker, accepting a model request.* One system message inside the list of
messages is moved out as today, whatever the number of other messages. More than
one such message, or one with content that is not text, is still refused with 400.
The other messages are passed on in their order, unchanged.

*What the broker prints.* The same two lines, with the second now carrying the
tool's result:

```text
MCP tools: mcp__lab__lab_echo
MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}
```

The MCP gateway logs one `tool_called` line with the user and `lab_echo`. For a
user whose rules hide `lab_echo`, the tool is not offered, the mock replies
`MOCK_OK`, and no call is made.

**Scope.**

- `components/mock-llm`: the scripted replies and their tests.
- `components/broker/broker.py`: the launch option and the message handling, with
  tests, and each changed check shown to be tested.
- `components/gateway/manual_claude_check.py --mcp`: expects the tool call and the
  new reply.
- Documentation: the mock model's, broker's and MCP gateway's READMEs, the root
  `README.md` (the limitation is removed), and a new section with two diagrams in
  `docs/concepts/claude-code-to-tool-server.md` on how a tool call works in Claude
  Code. The owner asked for the diagram at approval.
- The capability map in `workflow/PRODUCT.md`, and the roadmap row.
- A live lab run on one Mac, recorded in the task folder.

**Non-goals.**

- A general scripting language for the mock. It knows one tool and one argument.
- Calling `lab_add`, or more than one call in a turn.
- Tool use in the Bedrock adapter. It stays text-only; that is a backlog line.
- The hardware key in MCP mode. That is the next task, `signer-mcp-address`.
- A new line in the broker's output listing the tools that were called. The reply
  and the MCP gateway's log already show it.
- The mock model checking that a tool result belongs to a call it made. It trusts
  the conversation it is sent, as a mock may.

**Other requirements.**

- Claude Code still never receives a gateway token, a key or an AWS credential, and
  the secret and configuration file handling in the launch are unchanged.
- Nothing new is logged. The tool's result reaches the terminal as Claude Code's
  reply, not a log line.

**Acceptance criteria.**

- [ ] The mock model's tests cover the three replies, as JSON and as a stream, and
      that a request offering no `lab_echo` tool gets today's reply byte for byte in
      its text.
- [ ] A broker test sends the four-message follow-up Claude Code sends and sees it
      reach the gateway with the system message moved; two inline system messages
      are refused with 400.
- [ ] A broker test shows the launch passes the permission option in MCP mode only,
      and that it names the `lab` server and nothing wider.
- [ ] For each changed broker check, weakening it makes at least one test fail; the
      list is in the task's record.
- [ ] `uv run python manual_claude_check.py --mcp` with the real Claude Code prints
      the two lines above and passes; with no option it passes as before.
- [ ] All seven test suites, the linter and the documentation check pass, and the
      broker suite passes on Linux with Python 3.12.
- [ ] A live lab run from a fresh clone ends with the two lines above and a
      `tool_called` line in the MCP gateway's log.
- [ ] The root `README.md` no longer says no model asks for a tool.

**Open questions.** None beyond the choices put to the owner at approval.
