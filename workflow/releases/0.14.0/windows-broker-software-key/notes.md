# Notes: windows-broker-software-key

Working notes while the task is open. Distilled into the record and deleted when
it closes.

## Next action

Unit 9: the owner runs [windows-laptop-check.md](windows-laptop-check.md) on the
Windows laptop and sends back what it shows. Then unit 10 (the PowerShell page for
joining an AWS host, the diagram, the limitations), 11 (the Mac's evidence), 12
(verifier) and 13 (the live run).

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
- One check has no test that fails without it: that the key file that was opened
  is in the folder that was checked (the comparison of the two full names in
  `read_private`). It guards against a folder swapped between the two opens, which
  a test cannot arrange. To name in the record and to the verifier.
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
