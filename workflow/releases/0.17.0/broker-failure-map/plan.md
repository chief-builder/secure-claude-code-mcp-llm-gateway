# Plan: broker-failure-map

Consumes: [spec.md](spec.md)

**Design summary.** No new structure. New tests go into the broker's existing
test files beside the tests of the same function; each gets an entry in
`workflow/verification/properties/mutants.toml` (ids `M-FMAP-<stage><letter>`)
that removes or weakens the one check. The row numbers below (2.5, 8.15 and so
on) are those of [raw-failure-points.md](raw-failure-points.md). No plan
approval was asked for: no check changes, only tests of checks. If a new test
shows a check does not hold, the work stops and the owner is asked.

Of the 36 protecting checks without a proven test, three live in the sign-in
code of `components/oauth-lab` (rows 4.2, 4.3, 4.7). The spec keeps that code
out: they are named in the page with their existing tests and filed on the
backlog. The other 33 are built here.

**Units.** One at a time: they share two files.

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | Client key file on Mac and Linux: tests for rows 2.1 (folder is a link), 2.4, 2.5, 2.6, 2.9, 2.11; entries for those and for 2.3 and 2.7 | The new tests pass; each entry is "caught" | **done**: 8 tests, 13 entries (M-FMAP-2a to 2m), all caught |
| 2 | The signing helper's client: tests for 3.4, 3.9 (another id, an extra member), 3.10; entries for those, and for the Mac paths of 3.8 and 7.1 | same | todo |
| 3 | Tokens the broker was issued: tests for 4.12, 4.13 (`exchange_token` in `components/gateway/lab_invoke.py`), 5.5 at start; entries for those and for 5.6, 5.9 | same; gateway suite passes too | todo |
| 4 | Each request: tests for 6.4, 8.15, 8.24 and 8.25 apart; entries for those and for 8.2, 8.12, 8.26, 8.29, 9.3, 9.4, 9.8, 9.10 | same | todo |
| 5 | Renewal and the end: entries for 10.1, 10.3, 10.5, 10.6, 11.4; the failure branch of 12.2 only if it can run on GitHub's Windows machine | same | todo |
| 6 | The seven faults: each run where safe, output kept in `notes.md`, a backlog line each | Seven backlog lines, each "shown" or "read only" | todo |
| 7 | The pages: `docs/broker-failure-points.md`, `docs/concepts/broker-failure-map.md` with diagrams, the limitation "what only the broker enforces" in `docs/limitations.md` and the root README, the docs index, `workflow/PRODUCT.md` | Docs check passes; diagrams seen on GitHub | todo |
| 8 | Whole list of deliberate mistakes, all suites, lint, a `python:3.12-slim` run if a new test starts a process | Nothing uncaught that was caught before; all green | todo |
| 9 | Independent verifier; findings answered in `outcome.md`; roadmap row; pull request | Every check line read | todo |

**Risks.** A new test may show a check that does not hold: stop and ask.
Adding constants changes which examples the property tests try (a known
pitfall), so unit 8 runs the whole list, not only the new entries. The list has
261 entries before this task and takes long; it runs once, in the foreground
order CI would use, never in parallel.
