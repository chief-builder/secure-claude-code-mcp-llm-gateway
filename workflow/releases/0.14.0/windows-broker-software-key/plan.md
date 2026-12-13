# Plan: windows-broker-software-key

Consumes: [spec.md](spec.md)

Approved by the owner on 2026-12-12. It needed approval because it changes the
broker's local boundary and its key handling.

**Design summary.**

*Where the Windows code lives.* A new module, `components/broker/broker_windows.py`,
holds everything Windows-only. `broker.py` keeps its Unix code where it is and
chooses between the two at seven places (`sys.platform == "win32"`). The
alternative, moving both forms behind one interface, would move accepted security
code for no change in what a Mac does, and both lists of deliberate mistakes quote
that code by line.

*The key rule is split in two.* A plain function decides: given the file's owner,
whether it takes entries from above, and the list of who is on it, is this
acceptable to this user? It uses no Windows call, so it is tested on every machine,
gets property tests, and gets entries in the list of deliberate mistakes that run
on the Mac. A thin layer reads those facts from Windows and is tested only there.
The rule: owner is the signed-in user; entries are not inherited; every entry
that allows something names the user, SYSTEM or Administrators.

*Reading a key on Windows.* Open the folder and the file once each, without
following a link (`CreateFileW` with the flag that opens a link itself), refuse a
link or junction by its attributes, refuse a second name by the link count, read
the owner and the access list *from the open handle*, and read the key through that
same handle. Nothing is checked by name and then opened again, so nothing can be
swapped in between. All through `ctypes`, which Python brings: no new dependency.

*Making private things on Windows.* The client's folder and key
(`init-client`), the session's folder and the file with the session secret are
created with their access list given at creation, never created first and tightened
after. Files made by Claude Code inside the session folder take that folder's list.

*Starting and stopping Claude Code.* On a Mac a fixed-prompt Claude Code leads a
process group that is stopped as one. On Windows the broker puts Claude Code in a
job object set to end everything in it when the broker's handle closes. That
covers the broker stopping it on purpose and the broker dying for any reason. Only
Claude Code goes in the job, not the broker: the browser the sign-in opens must
outlive the broker. The job is joined just after the start; whether something
Claude Code starts in its first instant can escape is tried in unit 6, and if it
can, Claude Code is started suspended through `ctypes` instead.

*Being told to stop.* Windows has no `SIGTERM`. Ctrl-C arrives as it does on a
Mac. Ctrl-Break, and the window being closed, arrive through a console handler
(`SetConsoleCtrlHandler`): it cancels the broker's main task and holds Windows off
until the clearing-up is done, for which Windows allows about five seconds.

*The console.* Before an interactive session the broker reads the console's input
and output modes and puts them back afterwards, the Windows counterpart of what
`termios` does.

*The report's pipe.* On Windows the pipe is the one Python's process code makes,
which the trial showed working. Unit 6 tries the case the Mac's own pipe exists
for: a child that has ended while something it started holds the pipe.

*What Claude Code is given.* The Windows list is the eighteen names the trial
passed. None holds a secret.

**Units.** Each ends in a check and is committed before the next. "Windows job"
means the CI job unit 1 adds. Units 4 to 8 change security code or the boundary;
each lists the deliberate mistakes it will try.

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | A Windows job in CI (Python 3.12 and 3.14, not yet required) that runs the broker's suite. `broker.py` loads on Windows (`termios` only where it exists). The tests' stand-in for Claude Code, a `/bin/sh` script today, gets a Windows form. Tests of Unix-only behavior are skipped on Windows by name, with the reason. | The job runs to the end. Its passes, failures and skips are written in the record; failures expected here are named. Mac: broker suite 285 passed, 22 skipped, as before. | **done** |
| 2 | The variables Claude Code is given on Windows. | A test on every machine for the list; on the Windows job the stand-in starts with them. The model-checking list's entry that quotes this line still applies and is caught. | **done** |
| 3 | The key rule as a plain function, with example and property tests, and entries in the list of deliberate mistakes: owner not compared, inherited entries accepted, a foreign entry accepted, SYSTEM or Administrators treated as foreign. | Tests pass on the Mac and the Windows job. Each new entry is caught on the Mac. | **done** |
| 4 | The Windows layer: read owner and access list from an open handle; open without following links; create a folder or file with its access list. `read_exchange_key`, the session folder and `write_private` use it on Windows. | On the Windows job, with real files made wrong by `icacls` and `mklink`: another user's entry, inherited entries, a junction, a second name, a key inside the repository are each refused; a right one is read. Tried on a throwaway commit there: each check removed in turn, a test fails. | **done** |
| 5 | `lab_exchange.py init-client` and its key check on Windows. | On the Windows job: a folder made by `init-client` is accepted by the broker's reader; `icacls` shows three entries and no inheritance. Mac: authorization server suite 267 passed. | **done** |
| 6 | Start and stop on Windows: the job object, the report's pipe, the order of stopping and removing the folder. | On the Windows job: a stand-in that starts a second program at once, then is stopped, leaves neither; a stand-in that ends while its second program holds the pipe is reported ended within the time limit; the session folder is gone after each. Mistake tried: the job not joined, a test fails. | **done** |
| 7 | Being told to stop (Ctrl-Break, the window closed), and `--secure-signer` refused on Windows. | On the Windows job: a broker in a console of its own, sent Ctrl-Break, ends with 130, no stand-in left, no folder left. `--secure-signer` there ends with exit code 1 and one line, before any sign-in. Mistake tried: the refusal removed, a test fails. | **done** |
| 8 | The interactive session on Windows: the console's modes saved and put back. | On the Windows job, in a console of its own: a stand-in that changes the console mode and is stopped; the modes afterwards equal those before. | **done** |
| 9 | **Owner at the Windows laptop, offline.** A script like the trial's runs the real broker code with the installed Claude Code against stand-ins on the laptop: fixed prompt, MCP, and a short interactive session. It also settles why the request names the user (spec's open question 1). | The three runs end as the spec says. The cause of the name is written in the record; if it is not the folder's path, the spec comes back to the owner. | **done** |
| 10 | The PowerShell page for joining an AWS host; a diagram under `docs/concepts/`; lines under Known limitations and in `docs/limitations.md`; the capability map. | Docs check passes. The page's blocks are proven in unit 13, by pasting. | **done**: every block pasted in the live run |
| 11 | The Mac's evidence: every suite, both lists of deliberate mistakes in full, the three offline checks with the installed Claude Code, lint, `shellcheck`, the docs check; the broker's suite in a Linux container with Python 3.12; the hardware tests with the owner at the Mac. | All pass, with counts at least those of 0.13.0, written in the record. | **done** |
| 12 | Independent verifier pass on the whole change. Its findings answered in the record: fixed, filed, or accepted with a reason. | The record's table of findings. | **done**: findings answered in outcome.md |
| 13 | **Live run, owner at both machines.** The owner creates the AWS host from the Mac with the Windows laptop as the second machine, and runs every `aws` command. On the laptop, by the page alone: the three ways of running, closing the window during a session, the three refused key folders, and the host's logs read afterwards. The host is deleted at the end. | Each acceptance criterion of the spec marked with what was seen, in `live-run.md`. | **done**: [live-run.md](live-run.md) |
| 14 | Pull request with the roadmap row set to shipped. After the merge, on the owner's word, the owner adds the Windows job's two lines to branch protection. | All check lines read, the two new ones included. | todo |

Units 2 to 8 are built in that order; 9 follows 8; 10 can be written beside them.
The verifier (12) comes before the live run (13), so that the run costs AWS time
once, on the code that will merge.

**Risks.**

- *The CI machine is not a laptop.* A hosted Windows runner may have no console, a
  different user arrangement (it runs as an administrator) and no second user to
  make a foreign entry for. Early signal: units 1 and 4. If a check cannot be
  tested there, it moves to unit 9 on the laptop and the record says so.
- *An administrator's files.* A program run "as administrator" can make files
  owned by the Administrators group, not the user. The rule then refuses them,
  correctly but confusingly. Signal: unit 4 on the runner. The page tells people
  not to use an administrator's PowerShell.
- *The job object's first instant* (see Starting and stopping). Signal: unit 6's
  first test. The fall-back is named there.
- *Five seconds on a closed window.* If clearing up takes longer, Windows ends the
  broker and the folder stays, though Claude Code is still ended by the job.
  Signal: unit 7 and the live run. If it cannot be met, the spec's "no session
  folder" for a closed window comes back to the owner.
- *Python 3.12 against 3.14 on Windows* may differ in process handling, as they
  do on Linux. That is why the job runs both.
- *A Claude Code update* between now and the live run can change what the trial
  saw. The laptop's version is written in each record.
- *Size.* Fourteen units is a large task. If unit 8 proves much bigger than the
  rest, the interactive session on Windows is split off as its own task, on the
  owner's word.
