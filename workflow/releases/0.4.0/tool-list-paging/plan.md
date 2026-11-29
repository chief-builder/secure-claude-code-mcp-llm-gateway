# Plan: tool-list-paging

Consumes: [spec.md](spec.md)

**Design summary.** `forward` in `mcp_gateway.py` is split in two. `fetch` sends one
request to the tool server and returns the parsed reply and its size, under a size
limit it is given. `forward` calls it once for `tools/call`; for `tools/list` it
calls it in a loop of at most `MAX_PAGES` (20), passing each page's marker to the
next request and lowering the size limit by what has been read, all inside the one
existing deadline. The joined list is checked for duplicate names and filtered
once, at the end. The handler refuses a `cursor` from the caller before anything is
forwarded. No new data is stored and nothing outside this file changes.

Plan approval is not needed: token validation, DPoP, replay protection, key
handling and the broker's boundary are untouched, and the change is one file that
is easy to revert.

**Units.**

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | The paging loop, the limits, the refusal of a caller's marker, and their tests | `gateway` suite and linter pass | **done** |
| 2 | Show each check is tested: remove each of the six in turn, see a test fail, restore | Results listed in `outcome.md` | **done** |
| 3 | `README-mcp.md` limit replaced; paging diagram in `docs/concepts/mcp-gateway.md`; capability map | Documentation check passes | **done** |
| 4 | All suites, verifier, outcome record, roadmap row to shipped, pull request | Every CI job green | **done** |

**Risks.** The `broker` suite or the lab probe might depend on a marker passing
through; the signal is a failing test in unit 1.
