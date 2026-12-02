# Outcome: tool-server-error-event

Date: 2026-12-02
Playbook: bug fix
Roadmap line: tool-server-error-event (capability: MCP gateway)

This task was small enough that this record is its only artifact. It changes how
one kind of failure is named and answered in the MCP gateway. It changes no check
on a token, a proof or a tool, so no plan approval was asked for.

## The defect

When the connection from the MCP gateway to the tool server broke with an error the
HTTP library does not wrap, the gateway answered 503 and logged `replay_unavailable`.
That name means the store of used proofs has failed. Someone reading the log would
look in the wrong place.

## Reproduced

Offline, on `main` at `7f12d4d`, with a stand-in tool server that fails in three
places: while connecting, while its reply is being read, and on the second page of
a tool list.

| The stand-in raised | Reply before | Log before |
|---|---|---|
| An operating-system error (`OSError`, `ConnectionResetError`) | 503 | `replay_unavailable` |
| A runtime error, as a transport raises when closed under a request | a bare 500 | no line |

The roadmap line described the first row. The second row was found while
reproducing it.

## Root cause

`forward` in `components/gateway/mcp_gateway.py` turned the HTTP library's own
errors into `upstream_failed`, and assumed those were the only errors a connection
could raise. An operating-system error passed through it and reached the request
handler, whose one clause for such errors was written for the replay store. A
runtime error matched nothing.

## What was changed

- `forward` now maps an operating-system error and a runtime error from the call to
  the tool server to the failure it already had for a broken connection: status
  502, event `upstream_failed`. A timeout is still 504, and a reply that cannot be
  vouched for is still `invalid_upstream_response`.
- One kind of runtime error is deliberately left alone and passed on: the one the
  HTTP library raises when a reply is used wrongly. It means a mistake in the
  gateway's code or in a test's stand-in, not a broken connection. See
  Verification.
- Nothing else in the gateway changed. A failure of the replay store is still 503
  `replay_unavailable`, and a new test pins that.

## The missing tests

The roadmap line also asked for a test that the tool server's reply is closed when
the deadline or a caller's disconnect falls on a second or later page of a tool
list. A probe in `tool-list-paging` had shown the code does this; nothing kept it
so. The two existing tests, which covered only a single reply, now run for the
first, second and third reply.

## Checks shown to be tested

Each change was made on its own to the final code, the MCP gateway's tests run, and
the file restored. All ten were caught. Seven were tried before verification; the
verifier found three that no test caught, tests were added or corrected, and the
list was run again.

| Change | Test that failed |
|---|---|
| An operating-system error is not mapped | `test_a_broken_connection_to_the_tool_server_is_reported_as_the_tool_server` |
| A runtime error is not mapped | the same test |
| A runtime error named as a bad reply | the same test |
| Runtime errors folded into the connection clause (verifier) | `test_a_reply_nested_too_deeply_is_a_bad_reply_not_a_broken_connection` |
| A misused stand-in reply passes as a refusal (verifier) | `test_a_stand_in_reply_that_cannot_be_read_in_pieces_fails_loudly` |
| A disconnect leaves the tool-server request running (verifier) | `test_a_caller_that_disconnects_closes_the_tool_server_request` |
| The reply is not closed | `test_the_deadline_applies_to_the_tool_server` |
| The deadline applied to each page on its own | `test_the_deadline_covers_all_pages_of_a_tool_list` |
| The replay store's operating-system error not handled | `test_a_replay_store_that_fails_is_still_reported_as_the_replay_store` |
| The replay store's database error not handled | the same test |

## What was run

On the final code, offline, on this Mac: `gateway` 196 passed (113 for the LLM
gateway, 83 for the MCP gateway); `broker` 127 passed and 15 skipped (the hardware
tests, not run: nothing in the signer or the broker changed); `oauth-as` 98,
`mock-mcp` 28 and `mock-llm` 27 passed; `oauth-lab` 34 passed and 11 skipped (need
Keycloak); `tools` 28 passed; lint and the documentation check clean. The new test
fails on `main`'s code in all nine of its cases: six log `replay_unavailable` and
three let the error out.

### Live lab run

Asked for by the owner before merging. On one Mac, from a fresh clone of the branch
(commit `05bea21`) under the home folder, on 2026-12-02, with the lab created by
the setup blocks in `docs/quickstart.md` and `components/gateway/README-mcp.md` and
every service started by its documented command. The software key was used. The
owner signed in to Keycloak once; the second run reused the browser's session.

1. *The ordinary path.* The broker in MCP mode ended with exit code 0 and:

   ```text
   MCP tools: mcp__lab__lab_echo
   MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}
   ```

   The MCP gateway logged `dpop_nonce_required`, `discovered`, `tools_listed` and
   `tool_called`.

2. *The tool server stopped mid-session.* A script watched the MCP gateway's output
   and killed the mock tool server, and only it, as soon as the tool list had been
   served. The broker ended with exit code 1 and:

   ```text
   A tool call failed or was refused
   MCP tools: mcp__lab__lab_echo
   MOCK_TOOL_FAILED — lab_echo did not run: Error POSTing to endpoint:
   ```

   The MCP gateway's lines for that run, request IDs removed:

   ```text
   mcp_gateway event=dpop_nonce_required
   mcp_gateway event=discovered subject=synthetic-gateway-subject-01
   mcp_gateway event=tools_listed subject=synthetic-gateway-subject-01
   mcp_gateway event=upstream_failed subject=synthetic-gateway-subject-01 tool=lab_echo
   ```

What this does and does not show. It shows the gateway and the broker behaving
correctly, end to end, when the tool server goes away, and it is the first live
proof of the exit code added by `tool-failure-exit-code`. It does not show the
exact error this task fixes: a stopped tool server gives a refused connection,
which the gateway already named correctly before. An error the HTTP library does
not wrap cannot be produced on demand in the lab, so the offline tests are the
proof of that part.

The live run was at commit `05bea21`. What changed afterwards, on the verifier's
findings, is one clause that passes a misused-reply error on, and tests.

## Verification

Asked for by the owner before merging. An independent verifier agent tried twenty
kinds of error from the tool-server connection, while connecting and while reading,
and compared the branch with `main`. It could not break the fix: nothing that was
named correctly before is named wrongly now, no error from elsewhere can be named
`upstream_failed`, and no tool-server error can still reach `replay_unavailable`.
It found the following.

1. *The disconnect test passed when a disconnect closed nothing.* It checked for
   the closed reply only after the test's event loop had been torn down, which
   closes everything. The weakness is older than this task, but this task extended
   the test and claimed the coverage. Fixed: the check is made when the gateway
   answers.
2. *The same misnaming exists for the authorization server.* A broken connection to
   it can still be logged as `replay_unavailable`. Not a regression, and the fix is
   in token-validation code, so it is filed in the backlog. The records that
   implied the replay store was the only other source are corrected.
3. *The new runtime-error clause would hide a known test mistake.* A stand-in reply
   built the wrong way raises a runtime error of the HTTP library's own. Before,
   that stopped the test loudly; with the new clause it became a quiet 502 that a
   "refused reply" test would accept. Fixed: that kind is passed on, with a test.
4. *Nothing pinned that a reply nested too deeply is a bad reply.* Its error is a
   kind of runtime error. Test added.
5. *Small naming effects, accepted.* If the deadline fires and closing the reply
   then fails, the answer is 502 `upstream_failed`, not 504. A certificate error
   from the tool server would now be `upstream_failed`; the tool server is reached
   over plain HTTP, so it cannot occur.

## Decided on the owner's behalf

- A runtime error from the call to the tool server is treated as a broken
  connection too. It is the less certain of the two: the same kind of error could
  one day come from a mistake in the gateway's own code, and would then be named
  `upstream_failed`. The request is refused either way, and a named line was judged
  better than a bare 500 with none.
- The README test counts for the gateway were stale from two releases and were
  brought up to date: 194, of which 113 and 81.
- I first proposed no live lab run and no independent verifier, as a rounding down.
  The owner asked for both before merging. Both were done; see above.

## Limits

- A broken connection to the authorization server can still be logged as
  `replay_unavailable`. Filed in the backlog.
- Some rarer errors from the tool-server call, and an unplanned error anywhere else
  in the MCP gateway, still give a bare 500 with no audit line. Filed in the
  backlog.
