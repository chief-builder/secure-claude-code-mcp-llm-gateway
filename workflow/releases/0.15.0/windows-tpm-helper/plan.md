# Plan: windows-tpm-helper

Consumes: [spec.md](spec.md) and [what the trials showed](trial-result.md)

Approved by the owner on 2026-12-13. It needed approval because it is key-handling code.

**Design summary.**

*One program, one file.* `components/broker/native/TpmSigner.cs`, about the size
of the Swift helper, built by `csc.exe` into one `.exe`. It has four parts: the
key, the lock check, the reading and writing of JSON lines, and the loop that
answers requests. Nothing is shared with the Swift source; the two are kept
alike by the tests, which are the same tests for both.

*The key.* Made in the "Microsoft Platform Crypto Provider" as the trials made
it: P-256, signing only, export policy "none", with a random secret of 32 bytes
given at creation. Its name is `secure-claude-lab-session-`, then the helper's
process number and the time the helper started. At start the helper checks: the
store answers the question only the TPM-backed store answers (its platform,
which must begin `TPM-Version:`); the private key is refused in each of the four
export forms; a signature verifies with the public key outside the store. Each
signature is asked for with the flag that forbids Windows to show a window, and
is verified before it is sent.

*The key's end, and keys left behind.* Every way the helper ends by itself
(end of input, a refused request, a locked screen, an error) deletes the key
first. A helper that is killed cannot. So at start the helper lists the keys
under its prefix and deletes each one whose name gives a process number and
start time that no running process has; a key whose helper is still running is
left alone, so two sessions in two windows do not disturb each other. Whether a
key can be deleted without its secret is not yet known (see Risks).

*The lock check.* The session's lock flag, read as the trial read it (the number
at byte 16 of the session's information, read by its position, not through a
declared structure). Unlocked means: the call worked, the answer is long enough,
the level is 1 and the flag is 1. Anything else counts as locked. Checked at
start, before each signature, and every 250 milliseconds by a second thread.

*JSON, by hand.* A request is one object whose members are all strings, so the
reader accepts exactly that: no nesting, no numbers, no member twice. The writer
produces the form the broker writes (members in order, no spaces, the same
escapes), and a request is accepted only if writing it again gives the same
bytes, as the Swift helper does. The broker's client is already as strict about
the answers.

*The broker's client on Windows.* `hardware_signer.py` keeps its Unix waiting as
it is. On Windows a thread reads the helper's output into a queue and the
request waits on the queue, with the same five-second limit and the same limit
on an answer's size. Closing differs too: on Windows the client closes the
helper's input first and gives it two seconds to end by itself, so that it can
delete its key, and only then stops it by force. The alternative, one way of
waiting for both systems, would change accepted key-handling code on the Mac and
the model that was checked against it, for no gain there.

*Building.* `build_signer.py` picks by system: on Windows the C# source, the
list of addresses replaced in it the same way, and `csc.exe` from the Windows
folder. The helper's file name on Windows ends in `.exe`.

*What CI can and cannot show.* CI's Windows machine has `csc.exe` and no TPM. It
builds the helper, shows that the helper refuses to start there and that the
broker then starts no session, and runs the client's tests against the Python
stand-in helper. Everything that needs a key runs only on the owner's laptop,
with `SECURE_SIGNER_TEST_BINARY` set.

**Units.** Each ends in a check and a commit.

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | The client on Windows: waiting by a reader thread, closing by end of input first. The stand-in helper tests lose their Windows skip; the stand-in is started on Windows without a shell script. Entries in the Windows list of deliberate mistakes for the time limit, the size limit and the order of closing. | The `test-windows` job passes with the stand-in tests running; the broker's suite passes on the Mac and in a `python:3.12-slim` container; the new mistakes are caught in CI. | done 2026-12-13: CI run 49135984526, 279 passed on Windows (252 before), 3 of 3 new mistakes caught; Mac 293 passed, 32 skipped; Linux 3.12 the same |
| 2 | The helper and its build: `TpmSigner.cs`, the Windows path in `build_signer.py`, and `broker.py` accepting `--secure-signer` on Windows. CI builds the helper. A test, run where there is no TPM, shows the helper printing `secure_signer_unavailable` and the broker starting no session. | The `test-windows` job builds the helper and passes that test; on the Mac `build_signer.py` builds the Swift helper as before and the suite passes. | done 2026-12-13: CI run 49139195709, all eight jobs; on Windows 285 passed, then 28 passed against the variant below, and 8 of 8 mistakes in the helper caught. The Swift build on the Mac is checked in unit 5. |
| 3 | First run on the owner's laptop. The existing hardware tests against the TPM, and new ones: a key opened by name without the secret does not sign; no key is left after a session; a key left by a killed helper is cleared at the next start; a second helper leaves a running helper's key alone. Then the helper's checks shown able to fail: each mistake made in a copy, the helper rebuilt, the tests rerun. By hand: locking the screen ends a session. Fix what this finds, and repeat. | The owner pastes the output: every hardware test passes, every mistake is caught, and the lock ends the session. Recorded in `laptop-check.md`. | done 2026-12-13, in one sitting: 31 hardware tests passed, 311 in the whole suite, 9 of 9 mistakes caught, the lock ended the helper. A key can be deleted without its secret. |
| 4 | Documentation: the Windows page, the helper's README, the root README's table and Known limitations, `docs/limitations.md`, the Windows laptop diagram, and the comparison of a TPM-held key with a Secure Enclave one. | The docs check passes; each PowerShell block is one the owner pasted in unit 3 or pastes in unit 6. | written 2026-12-13; the docs check passes; the blocks of the Windows page's new section are pasted in unit 6 |
| 5 | Verify the whole: every suite, lint, both lists of deliberate mistakes whole, the models that describe the client, the three offline checks with the installed Claude Code, the 22 hardware tests on the Mac with a freshly built Swift helper (the owner at the Mac). Then an independent verifier pass, its findings answered in this folder. | All pass; skips reported as skips; the verifier's findings each have an answer. | done 2026-12-13, see [outcome.md](outcome.md); the helper changed after the laptop check, so the laptop's tests are run once more in unit 6 |
| 6 | The live run: the owner creates an AWS host from the Mac; from the Windows laptop with `--secure-signer`, sign-in, exchange, a model request, a tool list and call, a session past one renewal, a locked screen, and a fixed prompt with `--text-only`. The stack is deleted. | Recorded in `live-run.md` with the host's log lines; nothing left on AWS. | done 2026-12-13, with a run of a real model added at the owner's wish |
| 7 | Close: the roadmap row and the product file, the pull request with every check line read. The merge is the owner's word. | Pull request open, all check lines passing. | done 2026-12-13 |

**Order and why.** Unit 1 changes no key handling on the Mac and is proven
entirely in CI, so it goes first and alone. Unit 2 can be proven in CI only as
far as "builds, and refuses without a TPM"; unit 3 is where the helper is really
tested, and it needs the owner at the laptop, so everything that can be ready
before it is. The documentation waits for unit 3 because the trials have already
changed what the page must say once.

**Risks.**

- *Deleting a key without its secret.* If the store refuses, keys left by a
  killed helper cannot be cleared by the next one. They are useless to anyone
  (nobody has the secret) and take a small file each. The page would then give
  the one command that removes them. If the store allows it, another program can
  delete a running session's key and so end the session; that is a listed
  limitation, of the same kind as stopping the broker.
- *The helper cannot be tested by CI.* A mistake in the helper's own code is
  found only on the owner's laptop. Unit 3 may take more than one sitting.
- *Closing the window.* Windows ends the helper without warning when its
  PowerShell window is closed. The key is then left for the next start to clear.
- *The older C# dialect.* No surprises in the two trial programs, which use the
  same calls; the JSON code is new and is where a mistake is most likely.

**Not in this plan.** What the spec's non-goals list. Also: no change to
`broker_windows.py`'s job object (the helper ends when its input closes, which
the broker's death causes), and no test mode in the helper.

**Changed while building** (each decided without asking; the owner hears of them with unit 3).

- *CI does test the helper's own code, through a variant the tests build.* The plan
  said CI could show only that the helper builds and refuses without a TPM. The
  tests now also build the helper's source with four changes (the software key
  store, no secret, no question about the TPM, one export form not tried) and run
  the hardware tests and the list of deliberate mistakes against it, on every
  push: `components/broker/tests/tpm_tools.py`. The helper a person builds has no
  such mode; the spec's non-goal stands. What only a TPM shows is still left to
  the laptop: the secret, the two start checks, and the lock.
- *The helper ignores Ctrl+C and deletes its key when its window is closed.*
  Ctrl+C reaches every program in the window; the broker handles it and ends the
  helper's input. A closed window, a sign-out and a shutdown give the helper a few
  seconds, in which it deletes its key.
- *Unlocked also means "active".* Beside the lock flag the helper requires the
  session's state to be "active", so a disconnected remote session counts as
  locked.
- *The build refuses an output name that does not end in `.exe`*, because Windows
  would not start it.
- *The broker's line about a helper built for other addresses* now says "the
  signing helper" on both systems, and gives the `.exe` name on Windows.
