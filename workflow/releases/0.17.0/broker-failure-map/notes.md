# Notes: broker-failure-map

## Decisions made in flight

- The owner approved the spec on 2026-12-15 with three choices: tests and
  proof for all 36 protecting checks; each fault shown and filed, none fixed;
  a reason printed with `session_failed` as its own task in 0.17.0
  (`broker-failure-reasons`, added to the roadmap).
- Decided on the owner's behalf: three of the 36 (rows 4.2, 4.3, 4.7) are in
  `components/oauth-lab`, which the spec keeps out. They are named and filed,
  not built. To be said in the final report.
- Decided on the owner's behalf: no plan approval asked, because no check
  changes.

## Discoveries

- Five of the explorers' findings were checked by hand on 2026-12-15:
  `supervise_signer` cancels the run when the helper ends (fault 1);
  `Invocation.forward` turns every non-200 into 502 (fault 2); the 60-second
  limit covers a whole streamed reply and is already documented; the only test
  of the client key file's mode uses 0644; `HardwareProofClient.request` raises
  without closing when the request is too long (fault 7).
- The main list of deliberate mistakes is not run in CI on Linux, only the two
  Windows lists are. A new entry is proven only by running it here.

## Next action

Unit 2 of the plan: tests and entries for the signing helper's client. Unit 1 is committed; its tests in `components/broker/tests/test_broker.py` (from `key_folder` down) and its entries at the end of `mutants.toml` are the pattern for the rest: one test per condition, `match=` on the refusal's own words so that a different refusal does not pass for it, and one entry per part of a condition.
