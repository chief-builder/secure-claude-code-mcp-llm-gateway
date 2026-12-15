# Plan: broker-failure-map

Consumes: [spec.md](spec.md)

**Design summary.** No new structure. New tests go into the broker's existing
test files beside the tests of the same function; each gets an entry in
`workflow/verification/properties/mutants.toml` (ids `M-FMAP-<stage><letter>`)
that removes or weakens the one check. The row numbers below (2.5, 8.15 and so
on) are those of [raw-failure-points.md](raw-failure-points.md). No plan
approval was asked for: no check changes, only tests of checks. If a new test
shows a check does not hold, the work stops and the owner is asked.

Three of the 36 protecting checks without a proven test are in the sign-in code
of `components/oauth-lab` (rows 4.2, 4.3, 4.7). The first version of this plan left
them out; the owner had asked for all 36, so they were built in unit 5b.

**Units.** One at a time: they share two files.

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | Client key file on Mac and Linux: tests for rows 2.1 (folder is a link), 2.4, 2.5, 2.6, 2.9, 2.11; entries for those and for 2.3 and 2.7 | The new tests pass; each entry is "caught" | **done**: 8 tests, 13 entries (M-FMAP-2a to 2m), all caught |
| 2 | The signing helper's client: tests for 3.4, 3.9 (another id, an extra member), 3.10; entries for those, and for the Mac paths of 3.8 and 7.1 | same | **done**: 12 entries (M-FMAP-3a to 3k, 7a), all caught |
| 3 | Tokens the broker was issued: tests for 4.12, 4.13 (`exchange_token` in `components/gateway/lab_invoke.py`), 5.5 at start; entries for those and for 5.6, 5.9 | same; gateway suite passes too | **done**: 12 entries (M-FMAP-4a to 4i, 5a to 5c), all caught |
| 4 | Each request: tests for 6.4, 8.15, 8.24 and 8.25 apart; entries for those and for 8.2, 8.12, 8.26, 8.29, 9.3, 9.4, 9.8, 9.10 | same | **done**: 17 entries (M-FMAP-6a, 8a to 8i, 9a to 9g), all caught; 8.24 and two second checks cannot be told apart |
| 5 | Renewal and the end: entries for 10.1, 10.3, 10.5, 10.6, 11.4; the failure branch of 12.2 only if it can run on GitHub's Windows machine | same | **done**: 12 entries (M-FMAP-10a to 10k, 11a), all caught |
| 5b | The sign-in's checks (4.2, 4.3, 4.7) and the failure branches of `Job.add` on Windows (12.2) | same; the Windows entries in CI | **done**: 14 entries (M-FMAP-4j to 4w), all caught; W-BROKER-9 and 10 run in CI |
| 6 | The seven faults: each run where safe, output kept in `notes.md`, a backlog line each | Seven backlog lines, each "shown" or "read only" | **done**: six shown, one shown only by injection; filed |
| 7 | The pages: `docs/broker-failure-points.md`, `docs/concepts/broker-failure-map.md` with diagrams, the limitation "what only the broker enforces" in `docs/limitations.md` and the root README, the docs index, `workflow/PRODUCT.md` | Docs check passes; diagrams seen on GitHub | **done**; diagrams seen on GitHub |
| 8 | Whole list of deliberate mistakes, all suites, lint, a `python:3.12-slim` run if a new test starts a process | Nothing uncaught that was caught before; all green | **done**: 350 of 350 caught, all suites pass |
| 9 | Independent verifier; findings answered in `outcome.md`; roadmap row; pull request | Every check line read | **done** up to the merge, which is the owner's |

**Risks.** A new test may show a check that does not hold: stop and ask.
Adding constants changes which examples the property tests try (a known
pitfall), so unit 8 runs the whole list, not only the new entries. The list has
261 entries before this task and takes long; it runs once, in the foreground
order CI would use, never in parallel.
