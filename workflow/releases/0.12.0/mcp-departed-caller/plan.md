# Plan: mcp-departed-caller

Consumes: [spec.md](spec.md)
Status: draft — approval required (the broker's local boundary)

**Approach.** Reuse the watcher the MCP gateway already has, instead of writing
a second one. `until_finished_or_disconnected(request, work)` runs the work as a
task next to a task that waits for the web server's "disconnected" message;
whichever ends first wins, and both are cancelled and awaited before it returns.
It moves from `mcp_gateway.py` to `gateway.py`, where the checks shared by the
gateways and the broker already live. The broker's `/mcp` handler wraps its call
to `forward_mcp` in it. The handler already has a branch for a caller who left
(while the body is read): it logs `client_disconnected`, answers nothing useful,
and marks a tool call as failed. The new case lands in that same branch.

Cancelling `forward_mcp` releases the session's lock and closes the response to
the MCP gateway, both by the `async with` and `finally` already there. A proof
being made on the worker thread goes on and is thrown away, as today for a model
request.

**Risks.**
- The web server also says "disconnected" once a response is complete (a known
  pitfall). Here the watcher is cancelled before the response is returned, and
  nothing is awaited between the work finishing and the watcher's end except the
  cancellation itself. A test with the real server and a caller who stays guards
  it.
- Moving a function changes a line the lists of deliberate mistakes quote; both
  whole lists are rerun.

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | Move the watcher to `gateway.py`; the MCP gateway imports it. No behavior change. | Gateway suite passes unchanged. | todo |
| 2 | The `/mcp` handler uses it. Tests with the real web server: leaves during the proof (written, fails today), leaves while waiting its turn, leaves after sending, stays. | The four tests; broker suite. | todo |
| 3 | Deliberate mistakes for the new check; both whole lists; the timing models. | All caught; models hold. | todo |
| 4 | Broker README; the page on failures if needed; roadmap row. | Docs check. | todo |
| 5 | The whole: suites, lint, three Claude Code checks, Linux 3.12; live run of MCP mode with the owner signing in; verifier. | `MOCK_TOOL_OK`; findings answered in the outcome. | todo |
