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
- The `/mcp` handler sets it when a request whose `Mcp-Method` header says
  `tools/call` ends in anything but a successful result: a refusal by the gateway,
  a refusal by the broker itself once the caller has shown the session secret (a
  body that is too large, an ended session, a timeout, a stopped signer), a caller
  that disconnects, a tool that reports an error of its own, or an error nobody
  planned for. Once set, it stays set. A request that does not carry the session
  secret can never set it.
- A new function, `tool_call_succeeded`, decides what a successful result is:
  status 200, valid JSON, no `error` member, and a `result` object whose `isError`
  is absent or exactly `false`. It reads that one fact; nothing from the answer is
  kept or logged.
- At the end of the session, if the flag is set, the broker prints `A tool call
  failed or was refused` on standard error and exits with code 1. What Claude Code
  said is still printed. The line is printed also when Claude Code's report
  cannot be read.

Not changed: what is relayed, in either direction; every check at the local
boundary; the audit lines.

Documentation: the broker README, `docs/concepts/claude-code-to-tool-server.md`
and `docs/concepts/when-a-request-fails.md` now say what the exit code means.

## Decided on the owner's behalf

- Only tool calls count. A failed tool list or any other MCP request does not
  change the exit code: Claude Code may probe for things the gateway does not
  offer, and that is not a failure of the user's task.
- A request is known to be a tool call by its `Mcp-Method` header, not by reading
  its body, which the broker passes on unparsed. The header is compared without
  regard to case or surrounding spaces, so a spelling the gateway will refuse
  still counts as a tool call that failed. It is passed on exactly as it came.
- The exit code is 1, the same as for a turn Claude Code itself reports as failed.
- No new audit line. The log still says `mcp_request_relayed` for a call the
  gateway answered with a refusal, as before.
- No live lab run. The exit code is not protocol behavior, nothing sent to a
  gateway changed, and a refused call would need a changed tool policy and another
  sign-in. The offline tests use the real MCP gateway and a stand-in Claude Code.

## Checks shown to be tested

Seventeen changes were each made on their own to the final code, the broker's MCP
tests run, and the file restored. All were caught. Twelve were tried before
verification, two of which no test caught at first; the verifier then found six
more uncaught, the handler was reworked, tests were added, and the list was redone.

| Change | Caught by |
|---|---|
| The exit code ignores the flag; the line is never printed | `test_the_broker_exits_with_a_failure_when_a_tool_call_did_not_succeed` |
| The line is skipped when the report cannot be read | `test_a_failed_tool_call_is_said_even_when_the_report_cannot_be_read` |
| Every request counts; a later request clears the mark | `test_only_tool_calls_count_and_one_failure_is_not_forgotten` |
| No request counts; nothing is marked on the way out | `test_through_the_real_mcp_gateway_claude_code_would_see_only_its_allowed_tool` |
| The header compared exactly; a caller without the secret can mark the session; an ended session is not counted | `test_a_tool_call_the_broker_refuses_is_remembered_only_from_the_session_holder` |
| Success assumed until shown otherwise; any 2xx status accepted; the status not looked at; a JSON-RPC error counted as success; `isError` not looked at; `isError` of `null` or `0` accepted; an unparseable answer accepted | `test_the_session_remembers_a_tool_call_that_did_not_succeed` |

## What was run

On the final code, offline, on this Mac: `broker` 127 passed and 15 skipped (the
hardware tests, not run: nothing in the signer changed); `gateway` 179, `oauth-as`
98, `mock-mcp` 28 and `mock-llm` 27 passed; `oauth-lab` 34 passed and 11 skipped
(need Keycloak); `tools` 28 passed; lint and the documentation check clean. The
new tests fail on `main`'s code.

## Verification

An independent verifier agent ran the broker against the real MCP gateway and the
mock tool server with both lab tools, and found no genuine success judged a
failure. It found the following in the first version.

1. *A tool call the broker itself refused was not counted*: a body over the size
   limit, an ended session, a wrong content type. The flag was decided only after
   the body had been read. Fixed: it is decided from the header at the start, and
   set only for a caller that showed the session secret.
2. *The line about a disconnecting caller could never run.* Fixed by the same
   change, with a test.
3. *An error nobody planned for was not counted.* Fixed: the flag is set on the way
   out however the request ended.
4. *The failure line was not printed when Claude Code's report could not be read.*
   Fixed, with a test.
5. *The README promised more than the code did.* Reworded.
6. *Six changes no test caught.* Tests added; see above.
7. *A call still waiting for its answer when Claude Code exits is not counted.* Not
   fixed: see Limits.

## Limits

- A tool call sent with no `Mcp-Method` header at all is not counted. The MCP
  gateway refuses such a request, and Claude Code always sends the header, so this
  needs a client that is not Claude Code.
- A tool call still waiting for its answer when Claude Code exits is not counted:
  the broker reads its note once, when Claude Code ends. Claude Code waits a long
  time for a tool, so this needs a client that gives up early. Accepted.
- The broker cannot tell a call the model should not have made from one that
  should have worked. Any tool call that did not succeed gives exit code 1.
