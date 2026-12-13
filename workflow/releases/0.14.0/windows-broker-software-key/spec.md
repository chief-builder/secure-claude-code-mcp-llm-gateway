# Spec: windows-broker-software-key

Consumes: [intent.md](intent.md) · [what the Windows trial showed](windows-trial-result.md)
Status: **approved** by the owner on 2026-12-12

**Behavior.** After this change the broker runs on Windows 11 as it does on a Mac,
with the software DPoP key.

1. *Running it.* From PowerShell, with the tunnels to an AWS host open, the
   broker's command line is the one a Mac uses. It opens the Keycloak sign-in in
   the browser, exchanges the sign-in for gateway tokens, checks them, starts
   Claude Code, and ends with Claude Code's exit code. All three ways of running
   work:
   - a fixed prompt, with `--text-only` or without, ending with the mock's
     `MOCK_OK` line;
   - a fixed prompt with `--mcp-gateway-ca`, ending with the list of MCP tools and
     the `MOCK_TOOL_OK` line;
   - `--interactive`, a session a person types in, with its tokens renewed for up
     to an hour after the sign-in, with or without the MCP tools.
2. *What Claude Code is given.* The same as on a Mac: the broker's own address on
   `127.0.0.1`, a session secret that is not a gateway token, a private
   configuration folder, built-in tools off. Of the person's variables it is given
   a fixed list of names Windows programs need, `SystemRoot` among them, and no
   others; never a token, a key or an AWS credential.
3. *The client key.* `lab_exchange.py init-client` makes the client's folder and
   key on Windows so that only the person can use them. The broker refuses, before
   any sign-in, a folder or key file that:
   - is not owned by the signed-in user;
   - takes access entries from the folder above it;
   - lists anyone other than that user, SYSTEM and the Administrators group
     (the owner's choice on 2026-12-12: an administrator can take any file anyway,
     as root can on a Mac);
   - is a link or a junction, or a key file with a second name;
   - is inside the repository.

   The refusal says what a Mac's does, in Windows' terms. The Mac's own check does
   not change.
4. *The broker's own private files.* The folder the broker makes for a session,
   and the file in it that holds the session secret in MCP mode, are protected by
   the same rule as the client key, made so by the broker and not assumed from
   where the folder is.
5. *Ending.* When the broker ends, for any reason, Claude Code and everything it
   started have ended, the session's folder is gone, and after an interactive
   session the console behaves as it did before. This holds for: Claude Code
   finishing, the token's end, Ctrl-C, Ctrl-Break, the PowerShell window being
   closed, and a failure inside the broker. Ctrl-C ends with exit code 130, as on
   a Mac.
6. *The hardware signer.* On Windows `--secure-signer` is refused in one line
   before the sign-in: there is no helper for Windows yet.
7. *On a Mac and on Linux nothing changes*: the same commands, messages, exit
   codes and checks.

**Scope.**

- `components/broker/broker.py`, and `init-client` and its key check in
  `components/oauth-as/lab_exchange.py`.
- A page of PowerShell instructions for a Windows laptop joining an AWS host that
  a Mac created, the counterpart of "A second Mac" in `deploy/aws/README.md`:
  what to install, the tunnel key and the client key, what to hand the owner, the
  tunnels, the three ways of running, and removing the files afterwards.
- CI: a Windows job that runs the broker's suite and the tests of the client key
  set-up, on Python 3.12 and 3.14. The Mac-only and Linux-only tests in them skip
  there by name, and the count of skips is written in the task's record.
- A diagram under `docs/concepts/` of what is the same and what differs on a
  Windows laptop. A line each under Known limitations and in
  `docs/limitations.md` for what Windows does not have. The capability map.

**Non-goals.**

- The key in the Trusted Platform Module (`windows-tpm-helper`).
- Any server component on Windows, and the laptop side inside Windows Subsystem
  for Linux (decision 0006).
- Creating or deleting the AWS host from Windows: the host is created from a Mac.
  Filed in the backlog if the owner wants it.
- The all-local lab on Windows.
- Windows 10, Windows on ARM, and `cmd.exe`: not tried, not claimed.
- Real Bedrock from the Windows laptop: the live run uses the mock model.
- The other suites on the Windows job. They test server code, which Windows does
  not run.
- A person's shell command (`!`) and file (`@`) in an interactive session, which
  are theirs on Windows as on a Mac: a listed limitation already.

**Other requirements.**

- *Each Windows check is shown able to fail on Windows.* For every check this
  task adds (owner, inherited entries, a foreign entry, a link, a second name,
  the session folder's protection, the refusal of `--secure-signer`), the check is
  removed or weakened, a test is seen to fail on Windows, and the file is put
  back. The record lists which were tried and where (the Windows job on a
  throwaway commit, or the owner's laptop).
- *The Mac's evidence is not weakened.* Every Mac suite passes with at least the
  counts of 0.13.0, both lists of deliberate mistakes are rerun in full, the three
  offline checks with the installed Claude Code pass, and the hardware tests pass
  with the owner at the Mac.
- *No new dependency* unless the plan shows the Windows calls cannot be made
  without one; then it is named in the plan for approval.
- *The Windows job is required to merge* once it has passed on `main`. The owner
  adds its two lines to branch protection; that step is theirs.
- An independent verifier pass before the pull request, as for every task that
  changes code.

**Acceptance criteria.**

- [x] On the Windows job, the broker's suite and the client key tests pass on
      Python 3.12 and 3.14, and the skips are counted and named.
- [x] On the owner's Windows 11 laptop, joined to an AWS host by the written page
      alone, a fixed-prompt run with `--text-only` ends with `MOCK_OK` and exit
      code 0. *Met in part: the run against the host was without `--text-only`;
      the text-only profile ran on the laptop offline.*
- [x] There, a run with `--mcp-gateway-ca` lists the second user's two tools and
      ends with `MOCK_TOOL_OK`.
- [x] There, an interactive session answers a typed question, is still answering
      after its first tokens' end (so a renewal happened), and after Ctrl-C twice
      the console works and no `claude` process is left.
- [x] There, closing the PowerShell window during a session leaves no `claude`
      process and no session folder.
- [x] The host's logs for those runs show the exchanges and calls of the second
      user, and no token.
- [x] A client key folder with an entry for another user, one that takes entries
      from above, and one reached through a junction are each refused before the
      sign-in, in a test and by hand on the laptop.
- [x] `--secure-signer` on Windows is refused in one line, exit code 1.
- [x] Every PowerShell block of the page was pasted into an interactive PowerShell
      on the laptop as written.
- [x] Each Windows check was shown able to fail on Windows; the record lists them.
- [x] On the Mac: all suites, both lists of deliberate mistakes, the three offline
      checks, lint and the docs check pass; the hardware tests pass.
- [x] The verifier's findings are answered in the record.


Where each was met: [the live run](live-run.md) and [the outcome](outcome.md).

**Open questions.**

1. *The request names the Windows user* (finding 4 of the trial). Recommended:
   confirm the cause as the plan's first step; if it is the working folder's
   path, list it as a limitation of the Windows laptop in this task and do not
   move the folder, because any folder only the person can use is inside their
   profile. The alternative is to find a private place whose path does not hold
   the name, which is more design for a lab on a mock model.
2. *The report's pipe* (finding 3). A design question, settled by trying on the
   Windows job: whether the broker must own the pipe on Windows as it does on a
   Mac. No decision is needed from the owner unless the answer costs a behavior
   in this spec.
