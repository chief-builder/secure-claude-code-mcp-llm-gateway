# Outcome: windows-broker-software-key

Status: merged on 2026-12-13 (pull request 111), shipped in 0.14.0.

The broker and Claude Code run natively on Windows 11 with the software DPoP key.
This page is the task's record beside [the spec](spec.md), [the plan](plan.md)
and [the live run](live-run.md): what was decided along the way, what each kind
of evidence showed, the verifier's findings and their answers. It was the task's
working notes, kept as they were written; "so far" and "not yet" in a heading or
a sentence describe the day it was written. The Mac's final evidence, at the
tree that was merged: the three offline checks with Claude Code exit 0; the
property list 262 of 262 and the model-checking list 47 of 47; mock-llm 27,
mock-mcp 33, oauth-lab 143 (23 skipped), oauth-as 275 (16 skipped), gateway 660,
broker 291 (31 skipped: 22 hardware, 9 Windows-only), tools 185; lint,
`shellcheck` and the docs check pass.

After the merge the owner added the two `test-windows` lines to the branch
protection of `main` (2026-12-13).

## Decided on the owner's behalf, to read at the pull request

- The list the client key's access may hold, and that deny entries are accepted,
  other kinds of entry refused, and a file owned by the Administrators group
  refused (the last three are mine; the first is the owner's answer).
- The verifier's smaller findings that were accepted and not acted on, now one
  backlog line, `windows-broker-loose-ends`.
- A second list of deliberate mistakes for Windows, run by CI, in place of one
  throwaway commit.
- `--ssl-no-revoke` on the page's `curl.exe` lines, on the verifier's prediction;
  never shown to be needed.
- The run against the host without `--text-only`: I gave the owner the command
  without it and noticed afterwards. Recorded as met in part.

## The owner's Windows laptop, offline (unit 9, 2026-12-12)

Windows 11, an ordinary user, Python 3.14 from `uv`, the installed Claude Code,
following [windows-laptop-check.md](windows-laptop-check.md).

- *Tests.* The broker's suite: first 247 passed, 3 failed, 69 skipped. Both real
  failures were the tests' own: one started a program named `sleep`, which CI's
  Windows machine has and the laptop does not; one made a symbolic link, which an
  ordinary user may not. After the fix: **249 passed, 70 skipped**, none failed.
  The private-file tests: 21 passed, 3 skipped (giving a file away twice, making a
  link once: rights an ordinary user lacks, which CI's administrator has).
- *A fixed prompt*: `MOCK_OK`, exit code 0. *With tools*: both tools listed,
  `MOCK_TOOL_OK`, exit code 0.
- *A session typed in*: answered, left with Ctrl-C twice, exit code 0; the console
  worked afterwards, no `claude` process and no session folder were left.
- *Closing the window*: at first the session folder was left behind, with no
  `claude` process. The cause was the check script, which called the broker's
  launch code without the part of `run` that hears a closing window. With that
  added, the owner reported no `claude` process and no folder after closing the
  window.
- *Why the request names the Windows user*: Claude Code tells the model the path
  of its memory folder, which is inside the session folder, which the broker
  makes under the user's temporary folder: on Windows `C:\Users\<name>\AppData\...`.
  On a Mac the temporary folder's path has no name in it. Listed as a limitation,
  as the spec recommended.
- The dash in `MOCK_OK — ...` shows as other characters in PowerShell 5's console
  and in a file written by `Tee-Object`. The broker's output is unchanged; not
  acted on.

## The hardware tests on the Mac (2026-12-12)

With the owner at the Mac and the helper built from `native/SecureSigner.swift`
into a scratch folder (deleted afterwards), at commit `84343e7`: the broker's
suite **312 passed, 9 skipped**. All 22 hardware tests ran with the real Secure
Enclave; the 9 skipped are the Windows-only tests.

## The verifier's findings and their answers (unit 12, 2026-12-12)

Verdict: holds with caveats. It ran the Mac's suites, lint and docs check, and read
the Windows code against Windows' documented behaviour; it ran nothing on Windows.
It found the structure layouts, the handles, the rule against what Windows
enforces, the description string and the Mac and Linux side of the change sound.

1. *Claude Code ran for a moment before it was in the job*, so what it started in
   that moment would be outside it; the plan's trial of this was never made.
   **Fixed.** Claude Code is started suspended and let run only after it is in the
   job; if it cannot be added it is ended. New test: the add is delayed three
   seconds and nothing may have run. New entry `W-BROKER-7`.
2. *The Windows page named refusal messages the broker never prints.* **Fixed**:
   the page now says what is printed, `event=session_failed`, and what it likely
   means. The broker prints no reason on a Mac either; unchanged.
3. *Hearing a sign-out or a shutdown was claimed and is unsupported*: Windows
   documents those two as reaching services only. **Fixed in the words**: the
   concept page, the code's comments and a limitation now say the session's folder
   may be left; Claude Code is still ended by the job.
4. *Windows' own `curl.exe` will probably refuse the lab's certificates* because it
   asks about revocation. **Changed on the prediction**: `--ssl-no-revoke` added to
   the four lines. Proven or not in the live run.
5. *"Ended with the broker however it went" had no test.* **Fixed**: a test ends
   the broker without warning and looks for the stand-in. New entry `W-BROKER-8`.
6. *The closing window was tried only through the check script's copy of the
   wiring.* **Open until the live run**, where the real `broker.py` is closed.
7. Smaller things:
   - A user folder with a space, and one with letters outside ASCII: the page now
     says a space was not tried, and the saved paths are written as UTF-8.
   - *Accepted, not acted on*: the report's reading thread does not slow a child
     that floods its output (bounded by the report's limit while it is read); the
     job's end is waited for on the event loop for up to two seconds; an error
     other than a refusal in `read_private` leaves as `OSError`, which every
     caller catches; keys typed while a session stops may reach the prompt; in
     PowerShell 5 a log sent to a file with `2>` is wrapped and in UTF-16.
   - *Not checked by anyone*: whether Claude Code asks its trust question when
     the temporary folder's path is in Windows' short form. The laptop's
     interactive session did not ask.

The verifier could not check the sign-in, exchange and renewal on Windows: the
trial and the laptop check both go round them. The live run is the first time.

## The Windows job, run by run

- *First run* (commit `e439418`): no test ran. Two test files load Mac-only modules
  (`termios`, `pty`).
- *Second run* (commit after the stand-in got a Windows form), Python 3.12 and
  3.14 alike: **207 passed, 59 failed, 41 skipped.** The failures, by cause:
  - `os.O_NOFOLLOW` and `os.O_DIRECTORY` do not exist: reading the client key and
    writing a private file. 22 tests. Unit 4.
  - `os.killpg` does not exist: stopping Claude Code. 3 tests. Unit 6.
  - `NotImplementedError` from `loop.add_signal_handler`: being told to stop. 11
    tests. Unit 7.
  - "not a valid Win32 application": the stand-in for the signing helper is a
    `/bin/sh` script. 22 tests. Not this task; skipped on Windows by name from the
    third run on.
  - The suite's second run with other addresses fails because the suite does. 1 test.
- The log also shows "Task exception was never retrieved ... WinError 995" from
  the Windows event loop when a failing test leaves a listener behind. To look at
  again once the tests pass: it may be only an effect of the failures.

- *Third run*: 217 passed, 36 failed, 65 skipped, after the signing helper's tests
  were skipped by name.
- *Fourth run*, the file layer alone: 20 of its 23 tests passed, every refusal among
  them. The three that failed were the accepting ones: the structure Windows fills
  with a file's facts was declared with padding it does not have, so the count of
  names was read from the wrong place.
- *Fifth run*, with stopping and the console wired in: 240 passed, 7 failed. On
  Python 3.12 only, a child that had ended was not reported ended while a program
  it had started held the report's pipe, the case the Mac's own pipe exists for.
  The broker now owns the pipe on Windows too, and a thread reads it.
- *Sixth run*: both Windows jobs pass, 244 passed and 69 skipped; the file tests 24
  passed, none skipped.
- *Seventh run*, with the Windows-only tests of stopping, the session folder,
  Ctrl-Break and the console: **250 passed, 69 skipped** on Python 3.12 and 3.14;
  the file tests 24 passed. The runner has a console: neither the Ctrl-Break test
  nor the console test was skipped.
- *Eighth run*, with the list of deliberate mistakes for the Windows-only code: 11
  of 13 caught. The two that were not: a junction in place of the key folder, and
  a link in place of the key file. Each was still refused by another check.
- *Ninth run* (`49055085549`): the link in the test is now as private as a key, so
  being a link is all that is wrong with it, and that mistake is caught. The
  junction's entry was taken out, with the reason written in the list: its two
  checks cover each other. **12 of 12 caught**, on Python 3.12 and 3.14; the suite
  250 passed, 69 skipped; the file tests 24 passed.
- *Tenth run*, the verifier's fixes: 252 passed, 69 skipped; both new mistakes
  caught. One older entry no longer failed but hung: with Claude Code started
  suspended, never adding it to the job leaves it waiting for ever. The entry was
  rewritten to let it run outside the job.
- *Eleventh run* (`49061977023`): **252 passed, 69 skipped**; the file tests 24
  passed; **14 of 14** deliberate mistakes caught, on Python 3.12 and 3.14.

## What differs from the plan

- The rule and the file layer are in `components/oauth-as/windows_private.py`, not
  in the broker's folder: the key set-up (`lab_exchange.py`) is in `oauth-as` and
  cannot import from the broker. `components/broker/broker_windows.py` holds the
  job, the requests to stop, the console and the report's pipe.
- The report's pipe on Windows is the broker's own, read by a thread, not the one
  Python's process code makes: see the fifth run.
- The Windows checks are shown able to fail by a list of their own,
  `workflow/verification/properties/mutants-windows.toml`, which the Windows job
  runs on every push, not once on a throwaway commit.
- Two checks in `read_private` have no deliberate mistake that is noticed, because
  each covers the other: that the key folder is not a junction or link, and that
  the key file that was opened is in the folder that was checked. The second also
  guards against a folder swapped between the two opens, which no test arranges.
  To name to the verifier.
- Unit 10's pages are written (`deploy/aws/README-windows.md`,
  `docs/concepts/windows-laptop.md`, the limitation). No PowerShell block has been
  pasted on a Windows machine yet: that is part of units 9 and 13.

## The Mac's evidence so far (unit 11)

On 2026-12-12, at the commit of the ninth run: mock-llm 27, mock-mcp 33, oauth-lab
143 (23 skipped), oauth-as 275 (16 skipped), gateway 660, broker 290 (29 skipped),
tools 185; lint and docs check pass. The three offline checks with Claude Code
2.1.337 print `MOCK_OK`, `MOCK_TOOL_OK` and `BEDROCK_TOOL_OK`, exit 0. Linux with
Python 3.12 is CI's `test (3.12)` job, which passed on every push. Not yet: the
hardware tests with the owner at the Mac.

Both full lists of deliberate mistakes, same day: the model-checking list 47 of 47
caught; the property list 261 of 262. Not caught: `M-LOCAL-1e`, a second Host
header accepted when the right one is also there. The broker's code for that
check is unchanged; the generated examples no longer included the case, the
pitfall recorded after `broker-token-refresh` (new constants change the
examples). The case is now pinned in the fixed test beside it, and that rule's
six mistakes are caught again. The whole property list is to be rerun once more
before the pull request.
- New, not in the plan: `components/broker/manual_broker_check.py`, an offline check
  of the laptop side that needs no server code, for unit 9. It runs on a Mac too.

## Decided on the owner's behalf

- A key file with an entry that only takes access away (a "deny" entry) is
  accepted: such an entry lets nobody in. Any kind of entry other than "allow" and
  "deny" is refused.
- A file owned by the Administrators group is refused, also for a user who is an
  administrator. A program run "as administrator" makes such files. The page will
  say not to use an administrator's PowerShell.
- The Windows list of variables is the eighteen names the trial passed, not a
  smaller list found by taking names away one at a time.

## Skipped on Windows, by name

69 in the broker's suite on the Windows job:

- 22 hardware tests, skipped everywhere without the Secure Enclave helper.
- 14 in `tests/test_broker_interactive.py` and 5 in `tests/test_broker_renewal.py`
  (two tests, one with four cases): they give the broker a Unix pseudo-terminal.
  `tests/test_broker_on_windows.py` has the Windows tests of an interactive session.
- 23 in `tests/test_hardware_signer_stand_in.py`, 1 in
  `tests/test_broker_proof_wait.py` and 1 in `tests/test_broker_mcp.py`: the signing
  helper has no Windows form yet.
- 2 in `tests/test_broker_mcp.py` that run the two gateways' own code, which
  Windows does not run.
- 1 in `tests/test_broker.py`, the Mac's owner-and-mode test of the client key;
  Windows has its own beside it.

On a Mac, 6 tests in `tests/test_broker_on_windows.py`, 1 in `tests/test_broker.py`
and 16 in `components/oauth-as/tests/test_windows_private.py` are skipped: they ask
Windows about real files, processes and consoles.
