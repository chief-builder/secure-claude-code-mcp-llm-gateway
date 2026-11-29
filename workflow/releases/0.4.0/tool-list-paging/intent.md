# Intent: tool-list-paging

Date: 2026-11-29
Playbook: feature
Roadmap line: tool-list-paging (capability: MCP gateway)

**What is wanted.** The MCP gateway fetches every page of a tool server's tool list
itself and gives the caller one list, with the tools the user is not allowed
removed.

**Why.** A tool server may send a long tool list in pages, each ending with a marker
for the next. Today the gateway passes each page through on its own: it removes the
tools the user is not allowed and keeps the marker. A page whose tools were all
removed therefore arrives empty but still says "there is more", and the number and
size of the pages show how many tools were removed. The gateway's promise is that a
caller cannot tell a hidden tool from one that does not exist; the shape of the
pages breaks it. `README-mcp.md` lists this under Limits.

**Why now.** It is the one known gap in the per-tool rules, and the next task in
this release has Claude Code really call a tool through this gateway. The rules
should be whole before that is demonstrated.

**Who it is for.** Readers who use the gateway as a worked example of hiding tools
per user. A reader who copies the present page-by-page filtering copies the leak.

**Done looks like.** Whatever way a tool server splits its list into pages, two
users with different rules each get one complete list of their own tools and
nothing else: no marker, no empty page, no count. The README no longer lists the
limit, and says what remains.

**Constraints.** This changes a security check, so the task must show the check is
really tested: weaken it, see a test fail, restore it, and record which checks were
tried. Token validation, DPoP and replay protection are not touched. The lab's mock
tool server has two tools and sends them in one page.
