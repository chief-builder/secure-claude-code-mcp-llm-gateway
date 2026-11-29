# Spec: tool-list-paging

Consumes: [intent.md](intent.md)
Status: draft

**Behavior.** Only `tools/list` at the MCP gateway changes. The checks before it
(credential, token, proof, headers, replay) and the other two methods stay as they
are.

*One list.* For `tools/list` the gateway asks the tool server for the first page,
then for each following page with the marker the tool server gave (`nextCursor`),
until a page comes without one. It joins the pages, removes every tool the user is
not allowed, and replies with one list. The reply never carries a marker. As before
it is marked private and not to be cached. A user with no allowed tools gets an
empty list, whether the tool server has one page or many.

*A marker from the caller.* The gateway never hands out a marker, so a caller has
none to send back. A `tools/list` request that carries `cursor`, with any value, is
refused as invalid parameters (HTTP 400, JSON-RPC `-32602`), and nothing is sent to
the tool server. Today a caller's marker is passed to the tool server as received.

*Limits on the tool server.* The gateway stops and refuses the whole request, with
the same empty 502 it gives for any tool server reply it cannot vouch for, when:

- the list has more than 20 pages, which also ends a tool server that keeps sending
  the same marker;
- the pages together are larger than 1 MB, the limit that already applies to one
  reply;
- a tool name appears twice, on one page or on two;
- any page fails the checks a single page must pass today.

All pages together must arrive within the 30 seconds that one reply has today;
after that the answer is the existing 504. The caller gets a whole list or none,
never part of one.

*The log.* One `tools_listed` line per request, as today, whatever the number of
pages.

**Scope.**

- `components/gateway/mcp_gateway.py` and its tests.
- `components/gateway/README-mcp.md`: the limit is removed and the new behavior
  and what remains are stated.
- `docs/concepts/mcp-gateway.md`: a diagram of how the pages become one list.
- The capability map in `workflow/PRODUCT.md`, and the roadmap row.

**Non-goals.**

- Paging towards the caller. A caller gets the whole list in one reply. A user's
  list is bounded by the policy file, so it stays small.
- Paging in the mock tool server. It keeps sending two tools in one page; the tests
  stand in for a tool server that pages.
- Changes to the broker or the test client. Neither sends a marker today.
- Hiding how long the gateway takes. Fetching five pages takes longer than fetching
  one, so a caller who measures time can still guess that a list is long, though
  not what was removed. Accepted risk, stated in the README: closing it means
  caching the tool server's list, which is a larger design.
- Keeping a copy of the list between requests. Every `tools/list` fetches every
  page again.

**Other requirements.** Security: this is a change to a security check. Each new
check is shown to be tested by weakening it, seeing a test fail, and restoring it;
the record lists which were tried.

**Acceptance criteria.**

- [ ] A tool server that sends three pages, the middle one holding only tools the
      user is not allowed, gives a reply with exactly the user's tools, in the tool
      server's order, and no `nextCursor`. The gateway sent three requests, the
      second and third each carrying the marker from the page before.
- [ ] For the same paged tool server, a user with no allowed tools gets
      `"tools": []` and no `nextCursor`, the same reply as from a tool server with
      one empty page.
- [ ] `tools/list` with a `cursor`, whether a string or not, is refused with 400
      and `-32602`, and the tool server receives nothing.
- [ ] A tool server that never stops paging is refused with an empty 502 after 20
      requests.
- [ ] Pages that together exceed 1 MB are refused with an empty 502.
- [ ] The same tool name on two pages is refused with an empty 502.
- [ ] A bad second page (wrong shape, error, stream) is refused with an empty 502,
      and no part of the first page reaches the caller.
- [ ] A tool server that answers each page in time but all pages not within the
      deadline gets the 504.
- [ ] The existing gateway tests pass, changed only where they assert the old
      marker behavior. The lab probe against the SDK-built mock still passes.
- [ ] Each of these checks, when removed, makes at least one test fail: filtering
      the joined list, dropping the marker from the reply, refusing a caller's
      marker, the page limit, the size limit across pages, the duplicate check
      across pages. The task's record lists the result of each.
- [ ] All suites, the linter and the documentation check pass.
- [ ] `README-mcp.md` and the concept page describe the new behavior, with a
      Mermaid diagram that renders.

**Open questions.**

1. *A marker from the caller: refuse or ignore?* Recommended: refuse. It is what
   the MCP specification says to do with a marker the server did not issue, and it
   keeps a caller's value from ever reaching the tool server.
2. *Too many pages: refuse or cut short?* Recommended: refuse. A list cut at page 20
   would silently lack tools the user is allowed.
3. *A live lab run?* The project rule asks for one after a change to accepted
   protocol behavior. Recommended: none of its own for this task. The lab's tool
   server sends one page, so a live run would pass through the new loop once and
   could not show paging; the tests do. The next task, `scripted-mock-model`, ends
   with a live run that lists tools through this code. The owner decides.
