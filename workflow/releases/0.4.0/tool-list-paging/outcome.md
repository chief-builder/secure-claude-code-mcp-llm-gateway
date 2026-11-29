# Outcome: tool-list-paging

Consumes: [spec.md](spec.md), [plan.md](plan.md)
Date: 2026-11-29

## What was built

In `components/gateway/mcp_gateway.py`, `tools/list` now fetches every page of the
tool server's list, joins the pages, removes the tools the user is not allowed, and
replies with one list that carries no next-page marker. A request that carries a
marker (`cursor`) is refused with 400 and `-32602` before anything is forwarded.
More than 20 pages, more than 1 MB across the pages, a tool name that appears
twice, or any page that would be refused on its own gives the existing empty 502;
all pages share the one 30-second deadline, after which the answer is the existing
504. `tools/call` and the checks before either method are unchanged.

`README-mcp.md` replaces the old limit with the new behavior and what remains.
`docs/concepts/mcp-gateway.md` has a new section and diagram, "A tool list that
comes in pages".

## Differences from the spec and plan

None in behavior. One test assertion was added after verification: one
`tools_listed` log line per request, whatever the number of pages.

## What remains

A caller who measures how long `tools/list` takes can guess that a tool server's
list is long, though not what was removed. This is stated in the README and the
concept page.

## What was run

All offline, on this Mac, on 2026-11-29. No live lab run, by the owner's decision
recorded in the spec: the lab's tool server sends one page.

| Check | Result |
|---|---|
| `gateway` suite | 163 passed |
| `mock-llm`, `mock-mcp`, `oauth-as` suites | 8, 28 and 88 passed |
| `oauth-lab` suite | 34 passed, 11 skipped (need Keycloak) |
| `broker` suite | 82 passed, 6 skipped (need the hardware signer) |
| `tools` suite, lint, documentation check | 28 passed; no problems |

## Showing the checks are tested

Each check was weakened in `mcp_gateway.py`, the MCP gateway's tests were run, and
the file was restored. Every weakening made at least one test fail.

| Check weakened | How | Tests that failed |
|---|---|---|
| Filtering the joined list | Returned every tool | 6, among them `test_a_paged_tool_list_becomes_one_list_that_does_not_show_what_was_hidden` and the lab probe test |
| No marker in the reply | Returned to the old behavior: first page only, with its marker | 3, among them the same paged-list test |
| Refusing a caller's marker | Accepted any `cursor` | `test_refuses_everything_else` |
| The page limit | Allowed 21 pages | `test_refuses_a_paged_tool_list_it_cannot_vouch_for` |
| The size limit across pages | Each page got the full 1 MB | the same test |
| Duplicate names across pages | Checked the last page only | the same test |

The verifier agent repeated these on a copy of the module, with the same result,
and tried three more: not sending the marker to the tool server, returning part of
a list after a bad later page, and applying the deadline to each page instead of to
all. Each made a test fail.

## Verification by a second reader

The verifier agent could not break the behavior. It compared `tools/call` on this
branch and on `main` across 40 tool server replies and connection errors and found
them identical. It found two paths that work but have no test, and one misleading
event name that `main` already had; both are on the roadmap's backlog.
