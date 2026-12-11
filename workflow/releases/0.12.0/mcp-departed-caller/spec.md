# Spec: mcp-departed-caller

Consumes: [intent.md](intent.md)
Status: **approved** (by the owner on 2026-12-11)

**Reproduced** on 2026-12-11 with the real web server and a real connection: a
`tools/call` request whose caller closed the connection while the proof was being
made was sent to the stand-in MCP gateway 0.3 seconds later, with the session's
MCP token. The same test for a model request sends nothing.

**Root cause.** The `/mcp` handler in `components/broker/broker.py` waits for
`forward_mcp` and nothing else. It never asks the web server whether the caller
is still connected, and the web server does not cancel a request by itself.

**Behavior.** From the moment an MCP request has been read until its answer is
ready, the broker watches for the caller leaving. When the caller leaves:

- If the request has not been sent yet (it is waiting its turn behind another
  request, or for its proof), it is never sent.
- If it has been sent, the broker stops waiting and closes its connection to the
  MCP gateway. The MCP gateway already watches for exactly this and gives up its
  own call to the tool server. Whether the tool ran is then not known to the
  broker: a call that had reached the tool server may have completed.
- The broker logs `client_disconnected` with its request ID, as a model request
  does, and writes no answer.
- If the request was a tool call, it counts as a tool call that did not succeed:
  a fixed-prompt run then ends with exit code 1 and the line "A tool call failed
  or was refused", as for any failed tool call. An interactive session's exit
  code does not look at tool calls, today or after.
- The session goes on. The next request is served as usual.

A caller who stays sees no difference. A caller who leaves while the request body
is still being read is already handled, and stays so.

**Scope.** The `/mcp` handler; the watcher itself, which exists in
`components/gateway/mcp_gateway.py` (`until_finished_or_disconnected`) and moves
to a place both programs import; tests with the real web server; the broker
README's limitation, which goes; the page on failures if it needs a line.

**Non-goals.**
- Stopping a proof that is being made for a caller who left. The helper makes
  one proof at a time and cannot be interrupted; this stays a listed limitation.
- Undoing a tool call that already reached the tool server.
- Any change to model requests, to the MCP gateway's behavior or to what a tool
  call is (the `Mcp-Method` header).

**Other requirements.** This is the broker's local boundary, so the plan needs
approval, the new check is shown able to fail, and the task ends with a live run
of MCP mode.

**Acceptance criteria.**

- [ ] With the real web server: a tool call whose caller leaves during the wait
      for a proof is not sent; the log has `client_disconnected`; the session's
      failed-tool-call mark is set; the session stays usable.
- [ ] The same for a caller who leaves while the request waits its turn behind
      another request.
- [ ] A caller who leaves after the request was sent: the broker's connection to
      the stand-in MCP gateway is closed, without waiting for the gateway's answer.
- [ ] A request whose caller stays is answered as before; the existing MCP and
      model tests pass unchanged, including the model request that is not sent.
- [ ] Removing the watcher makes at least one test fail; the entry is in the list
      of deliberate mistakes, and both whole lists are rerun, since they name
      `broker.py`.
- [ ] The timing models are rerun. The relay model treats a caller who left as
      one more named failure; if that reading does not hold, the model is changed.
- [ ] All suites, lint, the three checks with Claude Code, and Linux with Python
      3.12 pass.
- [ ] A live run of MCP mode ends with `MOCK_TOOL_OK`, recorded in this folder.
- [ ] The broker's README no longer lists the gap.

**Open questions.** None.
