# Outcome: tool-failure-exit-code

Date: 2026-12-02
Playbook: bug fix
Roadmap line: tool-failure-exit-code (capability: MCP gateway)

This task was small enough that this record is its only artifact. The approach was
chosen by the owner on 2026-12-02, which also served as plan approval, because the
change is in the broker's relay path.

## The defect

When a tool call failed or was refused in MCP mode, the broker printed the mock
model's `MOCK_TOOL_FAILED` reply and exited with code 0. A script that trusted the
exit code was told the run had succeeded.

## Reproduced

Offline, on `main` at `0c1305c`: a stand-in for Claude Code made one tool call
through the broker, a stand-in gateway refused it, and the stand-in then reported
its turn as a success, as Claude Code does. `broker.launch` returned 0.

## Root cause

The broker took its exit code from two things only: Claude Code's own exit code and
the `is_error` flag of Claude Code's final result. Claude Code does not treat a
refused tool call as an error. It passes the refusal to the model and reports the
model's reply as a success.

## The decision

The owner was offered three ways for the broker to learn of a failed tool call:
note it itself, since it relays every call; read the tool results in Claude Code's
report, whose format can change with any update; or change nothing and document
it. The owner chose the first.

## What was changed

In `components/broker/broker.py`:

- The session has a new flag, `tool_failed`.
- The `/mcp` handler sets it when a request whose `Mcp-Method` header is
  `tools/call` does not end in a successful result. That covers a refusal by the
  gateway, a failure in the broker (a timeout, a stopped signer, a refused
  credential), a caller that disconnects, and a tool that reports an error of its
  own. Once set, it stays set.
- A new function, `tool_call_succeeded`, decides what a successful result is:
  status 200, valid JSON, no `error` member, and a `result` object whose `isError`
  is absent or exactly `false`. It reads that one fact; nothing from the answer is
  kept or logged.
- At the end of the session, if the flag is set, the broker prints `A tool call
  failed or was refused` on standard error and exits with code 1. What Claude Code
  said is still printed first.

Not changed: what is relayed, in either direction; every check at the local
boundary; the audit lines.

Documentation: the broker README, `docs/concepts/claude-code-to-tool-server.md`
and `docs/concepts/when-a-request-fails.md` now say what the exit code means.

## Decided on the owner's behalf

- Only tool calls count. A failed tool list or any other MCP request does not
  change the exit code: Claude Code may probe for things the gateway does not
  offer, and that is not a failure of the user's task.
- A request is known to be a tool call by its `Mcp-Method` header, not by reading
  its body, which the broker passes on unparsed. See Limits.
- The exit code is 1, the same as for a turn Claude Code itself reports as failed.
- No new audit line. The log still says `mcp_request_relayed` for a call the
  gateway answered with a refusal, as before.
- No live lab run. The exit code is not protocol behavior, nothing sent to a
  gateway changed, and a refused call would need a changed tool policy and another
  sign-in. The offline tests use the real MCP gateway and a stand-in Claude Code.

## Limits

- A tool call sent without the `Mcp-Method: tools/call` header is not counted. The
  MCP gateway refuses such a request, and Claude Code always sends the header, so
  this needs a client that is not Claude Code.
- The broker cannot tell a call the model should not have made from one that
  should have worked. Any tool call that did not succeed gives exit code 1.
