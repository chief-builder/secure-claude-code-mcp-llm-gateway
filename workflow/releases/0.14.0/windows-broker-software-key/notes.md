# Notes: windows-broker-software-key

Working notes while the task is open. Distilled into the record and deleted when
it closes.

## Next action

Unit 4: the Windows layer (read owner and access list from an open handle, open
without following links, create with an access list), then wire `read_exchange_key`,
the session folder and `write_private` to it on Windows.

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

- `tests/test_broker_interactive.py`, all 14: they give the broker a Unix
  pseudo-terminal. Unit 8 adds Windows tests of its own.
- Two tests in `tests/test_broker_renewal.py` that use the same helper.
- `tests/test_hardware_signer_stand_in.py`, all 23, and one test in
  `tests/test_broker_proof_wait.py`: the signing helper has no Windows form yet.
- The 22 hardware tests skip everywhere without the Secure Enclave helper.
