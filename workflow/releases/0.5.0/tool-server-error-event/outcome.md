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
- Nothing else in the gateway changed. A failure of the replay store is still 503
  `replay_unavailable`, and a new test pins that.

## The missing tests

The roadmap line also asked for a test that the tool server's reply is closed when
the deadline or a caller's disconnect falls on a second or later page of a tool
list. A probe in `tool-list-paging` had shown the code does this; nothing kept it
so. The two existing tests, which covered only a single reply, now run for the
first, second and third reply.

## Checks shown to be tested

Each change was made on its own, the MCP gateway's tests run, and the file
restored. All seven were caught.

| Change | Test that failed |
|---|---|
| An operating-system error is not mapped | `test_a_broken_connection_to_the_tool_server_is_reported_as_the_tool_server` |
| A runtime error is not mapped | the same test |
| A runtime error named as a bad reply | the same test |
| The reply is not closed | `test_the_deadline_applies_to_the_tool_server` |
| The deadline applied to each page on its own | `test_the_deadline_covers_all_pages_of_a_tool_list` |
| The replay store's operating-system error not handled | `test_a_replay_store_that_fails_is_still_reported_as_the_replay_store` |
| The replay store's database error not handled | the same test |

## What was run

On the final code, offline, on this Mac: `gateway` 194 passed (113 for the LLM
gateway, 81 for the MCP gateway); `broker` 127 passed and 15 skipped (the hardware
tests, not run: nothing in the signer or the broker changed); `oauth-as` 98,
`mock-mcp` 28 and `mock-llm` 27 passed; `oauth-lab` 34 passed and 11 skipped (need
Keycloak); `tools` 28 passed; lint and the documentation check clean. The new test
fails on `main`'s code in all nine of its cases.

## Decided on the owner's behalf

- A runtime error from the call to the tool server is treated as a broken
  connection too. It is the less certain of the two: the same kind of error could
  one day come from a mistake in the gateway's own code, and would then be named
  `upstream_failed`. The request is refused either way, and a named line was judged
  better than a bare 500 with none.
- The README test counts for the gateway were stale from two releases and were
  brought up to date: 194, of which 113 and 81.
- No live lab run and no independent verifier. No accepted protocol behavior
  changed, and the change is two clauses, each shown to be tested. This is a
  rounding down; say if a verifier pass is wanted.

## Limits

- An unplanned error anywhere else in the MCP gateway still gives a bare 500 with
  no audit line. That is filed in the backlog.
