# Plan: signer-invalid-json-close

Consumes: [spec.md](spec.md)

**Design summary.** One change in `HardwareProofClient.request`: the clause that
closes the helper and raises "Hardware signer unavailable" also catches the JSON
reader's error (`FoundationError`), next to the operating-system error and
`ValueError` it catches today. Nothing else in the function moves.

Considered and not chosen: catching every error there (`Exception`). It would also
hide a programming mistake in the client as "signer unavailable". The reader raises
exactly one kind of error, so naming it is enough; the test list covers the four
ways to reach it.

The tests need a helper that misbehaves on demand, and the real one never does. A
stand-in is a short Python script written to the test's temporary folder: it
answers the public-key request properly, with a public key the test made in memory,
and answers the next request with a line the test chose. It records each request it
receives in a file, so a test can show that nothing was sent after the failure.
These tests go in a new file, `test_hardware_signer_stand_in.py`, because the
existing file is skipped as a whole without the real helper.

**Units.**

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | The stand-in helper and the tests of the four bad answers, the closed helper, the silent second request, and the sign-in's error | The new tests fail on today's code for the reason the spec gives | **done** |
| 2 | The one-clause fix | The new tests pass; taking the fix out makes them fail again | **done** |
| 3 | Roadmap row, README limitation if any, task record | Docs check passes | **done** |
| 4 | Whole checks: all suites, linter, the `broker` suite on Linux with Python 3.12, the hardware tests against the real helper if it builds here | Results in the task record | **done** |
| 5 | Independent verifier pass; findings answered | Record updated | **done** |

**Risks.**

- The stand-in is a process started by a test: on Linux a pipe or a wait can behave
  differently (two project pitfalls). The Linux run in unit 4 is the signal.
- The real helper may not build on this Mac today. Then the hardware tests are
  reported as skipped, and the change rests on the stand-in tests.
