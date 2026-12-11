# Outcome: mcp-departed-caller

Status: merged on 2026-12-11 (pull request 94).

## Root cause

The broker's `/mcp` handler waited for its relay to the MCP gateway and nothing
else. The web server does not stop a request whose caller has left, and the
handler never asked whether the caller was still there, so a tool call was sent
for nobody. The handler for model requests has always watched.

## The fix

- `until_finished_or_disconnected`, the watcher the MCP gateway already had, moved
  unchanged from `components/gateway/mcp_gateway.py` to `gateway.py`.
- The `/mcp` handler in `components/broker/broker.py` runs its relay inside it. A
  caller who leaves lands in the handler's existing branch for a caller who left
  while the body was read: `client_disconnected` in the log, no answer, and a tool
  call marked as failed.

A request not yet sent is never sent. The wait for one already sent is given up
and the connection to the MCP gateway closed. The session goes on.

## How it was proven

All on 2026-12-11.

- The reproduction, with the real web server and a real connection: a tool call
  whose caller left while the proof was being made reached the stand-in gateway
  with the session's MCP token before the fix, and reaches nobody after.
- Four tests with the real web server: the caller leaves during the proof, while
  waiting its turn behind another call (which is answered, and a third call is
  served afterwards), after the request was sent with the gateway slow in its
  body, and with a gateway that never answers at all.
- Suites on this Mac: mock-llm 27, mock-mcp 33, oauth-lab 143 (23 live skipped),
  oauth-as 262, gateway 628, broker 284 (22 hardware skipped), tools 185; lint and
  docs check pass. Broker suite against the real Secure Enclave: 306 passed.
  The suites other than the broker's ran one commit before the last, which added
  one broker test and text.
- Linux, Python 3.12.16: every suite passed, on the final commit.
- The three offline checks with the installed Claude Code: passed.
- Timing models: 73 of 73 as expected. The relay model needed no change: a caller
  who left is one more failure the handler names, and marks the call before
  anything else happens.
- Live run from a fresh clone and a fresh lab, the owner signing in: the broker
  in MCP mode ended with exit code 0 and `MOCK_TOOL_OK — lab_echo returned:
  {"result":"MOCK_TOOL_CALL"}`; three `mcp_request_relayed`, no
  `client_disconnected`; the MCP gateway logged `tool_called …
  subject=synthetic-gateway-subject-01 tool=lab_echo`. A caller leaving was not
  staged live: it needs the session's secret, which only Claude Code holds.

## Checks broken on purpose

Five entries `V-LEFT-a` to `V-LEFT-e` in
`workflow/verification/properties/mutants.toml`, each caught: the watcher removed
(three entries, one for each of three tests), the abandoned work not cancelled,
and the send to the gateway shielded from being given up. Both whole lists were
rerun: 251 of 251 and 47 of 47 caught, before `V-LEFT-e` was added; that entry
was run by itself.

## Widened once

The same mistake was looked for at the other places a handler waits for another
service on a caller's behalf. Model requests in the broker and in the gateway are
watched by `Invocation`; the MCP gateway watches its call to the tool server. The
authorization server's token endpoint does not watch, and need not: an exchange
for a caller who left issues a token nobody receives and uses up a sign-in token
that caller sent itself.

## Verifier pass, 2026-12-11

Verdict: holds with caveats. Nothing it tried made an ordinary request look like
a departure or marked a successful tool call as failed: 200 calls on one
connection, pipelined calls, connections reset right after the reply, and nine
runs with the installed Claude Code.

| Finding | Answer |
|---|---|
| A caller who sends anything after the body and then closes is not noticed; the request is sent. The web server stops reading such a connection and reports no close | Not fixed here. True of model requests before this task too; needs the session secret; Claude Code does not do it. Stated in the broker's README and filed in the backlog |
| A caller who closes within about 0.1 ms before the proof arrives is still sent; the broker then gives up at once and marks the call | Accepted: it is the spec's "already sent" case, and no watcher can close that gap entirely. Stated in the README |
| No test covered a gateway that has not answered at all | Fixed: a test and entry `V-LEFT-e` |
| No line under `docs/concepts/` | A line added to the page on failures. No diagram: the idea, acting only for a caller who is still there, is not new, it now holds on both paths |

A half-close (the caller shuts its sending side and waits) is now logged as a
departure and not relayed. The verifier showed the web server closes such a
connection either way, so no answer is lost that used to arrive.

## What the verifier pass cost

To see whether the new tests fail on a busy machine, the verifier ran 28 endless
shell loops, two for each processor core, and ran the four tests 20 times. Its
clean-up did not stop the loops, and the owner's computer crashed some time
later. No spec criterion asked for load; the brief asked about timing margins
and did not forbid it. The rule is now in `workflow/PROJECT.md` under Workflow
amendments.

## Lesson

Captured as a pitfall in `workflow/PROJECT.md`: the web server reports no close
on a connection it has stopped reading.
