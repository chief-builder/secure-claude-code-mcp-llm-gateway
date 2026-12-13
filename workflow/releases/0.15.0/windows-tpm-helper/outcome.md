# Outcome: windows-tpm-helper

Status: shipped. Built, verified and run live on 2026-12-13; merged by pull request 116.

This page is the task's record beside [the spec](spec.md), [the plan](plan.md),
[the trials](trial-result.md) and [the laptop check](laptop-check.md): what was
decided along the way, what each kind of evidence showed, and the verifier's
findings with their answers.

## Decided on the owner's behalf

Listed with reasons at the end of [the plan](plan.md), under "Changed while
building": CI tests the helper's own code through a variant the tests build; the
helper ignores Ctrl+C and deletes its key when told to stop; "unlocked" also
means "active"; the build refuses a name without `.exe`; the broker's line about
a helper built for other addresses names no one system. After the verifier:

- A request to stop (Ctrl+Break, a closed window) prints nothing. It printed the
  word for a failure before.
- A request's identifier is checked letter by letter, not by the library, which
  took a few spellings the Mac's helper refuses.
- One finding is filed as an accepted risk and not fixed
  (`signer-write-without-limit` on the roadmap).
- The keyboard mode Claude Code leaves on in a window when the broker ends a
  session is filed (`console-keys-after-ended-session`), not fixed here: it is
  the broker's, and older than this task.
- The entry `M-WINKEY-2a` is removed from the main list of deliberate mistakes:
  it weakened the refusal of `--secure-signer` on Windows, which this task
  removes on purpose.

## What was run, on 2026-12-13

On the Mac, at commit `143332f` unless said otherwise:

- Every suite: mock-llm 27 passed; mock-mcp 33; oauth-lab 143 passed, 23 skipped
  (need Keycloak); oauth-as 275 passed, 16 skipped (Windows only); gateway 660;
  tools 185. The broker: 293 passed, 64 skipped (49 hardware, 15 Windows only).
  Lint and the docs check pass. The six suites other than the broker's were run
  at `a1cc51d`; nothing they import has changed since.
- The broker with a freshly built Swift helper, against the real Secure Enclave:
  the hardware tests 41 passed, 8 skipped (Windows only); the whole suite 334
  passed, 23 skipped. The Swift source is unchanged; 19 of the 41 are new in
  this task and the Mac's helper refuses everything they send.
- The broker's suite in a `python:3.12-slim` container: 293 passed, 64 skipped.
- The main list of deliberate mistakes, whole, at `a1cc51d`: 260 of 262 caught.
  The two that were not are this task's doing and are answered: one entry quoted
  a line of `broker.py` that changed (repaired, and caught when run again with
  the four other entries about the helper's addresses), the other is
  `M-WINKEY-2a`, removed as said above. The list now has 261 entries.
- The three offline checks with the installed Claude Code printed
  `Offline Claude Code adapter check passed`, `MOCK_TOOL_OK` and
  `BEDROCK_TOOL_OK`.
- The models (TLA+) were not run: none describes the helper's client, and no
  file a model is checked against changed.

On CI's Windows machine, run 49145331657 at `143332f`, all eight jobs passed. In
each Windows job: the broker's suite 286 passed, 71 skipped (the 49 hardware
tests and 22 named others); the private-file tests 24 passed; the hardware tests
against the software-store variant 48 passed, 1 skipped (the secret); 17 of 17
Windows mistakes and 15 of 15 mistakes in the helper caught.

On the owner's Windows laptop, against the TPM, at `3dfea99`, before the
verifier's changes, and again at `a797337` after them: see
[laptop-check.md](laptop-check.md). The second check found a fault in one new
test, fixed and run again there: the helper's tests 49 passed, the broker's
suite 330 passed and 27 skipped, 16 of 16 deliberate mistakes caught.

Live, against an AWS host, with the mock model and then Claude Haiku 4.5 on
Bedrock: see [live-run.md](live-run.md).

## The verifier's findings and their answers

An independent verifier read the work on 2026-12-13, at `a1cc51d`, to refute it.
Its verdict: "holds with caveats"; it found no way to make the helper sign what
it should not, delete a live key or leak a secret. The C# was checked by
reading.

| # | Finding | Answer |
|---|---|---|
| 1 | Checks in the helper with no test able to fail: the nonce's and the token's limits, an unknown member in a request for a proof or for the public key, the identifier, a missing operation, an empty or over-long line, bytes that are not UTF-8, the stop from the console, and more. The test of a member given twice could not fail for its reason. The test of a store that is not the TPM's was skipped in CI though it needs no TPM. | Fixed. Eighteen tests added, which also run against the Mac's helper; seven deliberate mistakes added (W-TPM-10 to 16). The duplicate test now sends a proper request with `op` twice. The store test runs in CI. What still has no entry is listed with reasons at the top of `mutants-tpm.toml`: the lock and the active session (by hand), three of the four export forms, the checks on what the key store returns, Ctrl+C, and a helper that cannot be asked about. |
| 2 | The broker's README still said `--secure-signer` is refused on Windows, and called the helper Secure Enclave only in four places. | Fixed. |
| 3 | The Windows page told a person to end a working helper with Ctrl-Break, which made it print the word for a failure; many laptops have no Break key. | Fixed: a request to stop prints nothing, a test shows it, and the page says Ctrl-Z then Enter. That exit is tried by hand on the laptop with the live run. |
| 4 | Statements past the evidence: that a program reading the helper's memory could use the key only "while the session lasts" (on Windows the key's file could be copied and put back); "refused a signature" (only "no secret" was tried); a Mac's signing time; that macOS ties the key to an unlocked Mac; a wrong count in the project file. | Fixed. The comparison and the limitation now say what was tried and what follows from how the store keeps keys, and the copied-file case is a listed limitation. The counts are corrected. |
| 5 | The helper took an identifier with a space or a sign in it, which the Mac's helper refuses. | Fixed: checked letter by letter, with tests and a deliberate mistake (W-TPM-15). |
| 6 | On Windows, a helper that writes far more than is read left the reading thread stuck and made every later close wait two seconds; a late answer was reported after seven seconds, one short of the test's bound. | Fixed: closing takes what the thread holds so that it can end; a test shows no thread is left and a quick close. The late-answer test's bound has room. Seven seconds is right on Windows: five for the answer, two for the helper to end by itself. |
| 7 | A request longer than Windows' pipe holds, written to a helper that has stopped reading, would wait with no limit. Not run. | Accepted risk, filed as `signer-write-without-limit`: it needs a helper that runs and does not read, which neither helper is. |
| | Could not check: that the key goes when the broker is killed or the window is closed. | A test now kills the helper's parent and finds no key; another sends the stop a closed window sends. Both pass in CI against the variant. |
