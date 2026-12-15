# Notes: broker-failure-map

## Decisions made in flight

- The owner approved the spec on 2026-12-15 with three choices: tests and
  proof for all 36 protecting checks; each fault shown and filed, none fixed;
  a reason printed with `session_failed` as its own task in 0.17.0
  (`broker-failure-reasons`, added to the roadmap).
- Corrected: the plan first left three of the 36 (rows 4.2, 4.3, 4.7, in
  `components/oauth-lab`) out. The owner's answer was all 36, so they were built.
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

- The test of "only one answer per sign-in" did not notice the check's removal:
  the listener had already closed. A direct test was added.
- On a Mac and Linux, `O_NOFOLLOW` in `write_private` adds nothing to `O_EXCL`.
- The probes of the seven faults and what they printed are in
  [outcome.md](outcome.md#the-seven-faults).

## Next action

Unit 8: read the result of the whole list of deliberate mistakes, run all suites
and the Linux container, then the verifier (unit 9).
