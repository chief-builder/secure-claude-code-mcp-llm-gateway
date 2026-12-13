# The helper on the Windows laptop, step by step

Commands to copy into Windows PowerShell on the laptop, one block at a time. They
build the signing helper, run its tests against the laptop's Trusted Platform
Module (TPM), show that the helper's checks can fail, and try the screen lock.
No lab, no AWS. About ten minutes.

The tests make keys in the TPM's key store whose names start with
`secure-claude-lab-session-`, and the helper deletes them.

1. Go to the lab's folder and take this task's branch:

   ```powershell
   cd $HOME\scc-lab
   ```

   ```powershell
   git fetch origin windows-tpm-helper
   ```

   ```powershell
   git switch --detach FETCH_HEAD
   ```

   ```powershell
   uv sync
   ```

2. Build the helper. It prints nothing when it works:

   ```powershell
   cd components\broker
   ```

   ```powershell
   New-Item -ItemType Directory -Force .env.native | Out-Null
   ```

   ```powershell
   uv run python native\build_signer.py -o .env.native\secure-signer.exe
   ```

3. Run the helper's tests against the TPM, and keep the report:

   ```powershell
   $env:SECURE_SIGNER_TEST_BINARY = "$PWD\.env.native\secure-signer.exe"
   ```

   ```powershell
   uv run python -m pytest -q -rs tests\test_hardware_signer.py | Tee-Object $HOME\tpm-check-1.txt
   ```

4. Run the broker's whole suite the same way. Two to three minutes:

   ```powershell
   uv run python -m pytest -q -rs | Tee-Object $HOME\tpm-check-2.txt
   ```

5. Show that the helper's checks can fail. Each of sixteen deliberate mistakes (nine
   at the first check) is
   made in a copy of the source, the helper is built from the copy, and a test
   must fail. A few minutes:

   ```powershell
   $env:SECURE_SIGNER_TEST_BINARY = "build"
   ```

   ```powershell
   cd ..\..
   ```

   ```powershell
   uv run python .claude\skills\verify-properties\scripts\mutants.py workflow\verification\properties\mutants-tpm.toml | Tee-Object $HOME\tpm-check-3.txt
   ```

   ```powershell
   Remove-Item Env:SECURE_SIGNER_TEST_BINARY
   ```

6. The screen lock. Start the helper by itself; it waits and prints nothing:

   ```powershell
   components\broker\.env.native\secure-signer.exe; "exit code $LASTEXITCODE"
   ```

   Lock the screen with the Windows key and L, wait a few seconds, and sign in
   again. The window should now show `secure_signer_session_locked` and
   `exit code 1`. If the helper is still waiting, say so, and end it with
   Ctrl+Break or by closing the window.

7. Paste the three reports and what step 6 showed:

   ```powershell
   notepad $HOME\tpm-check-1.txt
   ```

   ```powershell
   notepad $HOME\tpm-check-2.txt
   ```

   ```powershell
   notepad $HOME\tpm-check-3.txt
   ```

   The reports can hold your Windows user name inside a path. They hold no key
   and no token.

## What it showed, 2026-12-13

Run by the owner on the Windows 11 laptop (TPM 2.0, Intel), at commit `3dfea99`,
as an ordinary user. Nothing failed, and nothing had to be fixed and run again.

- **The helper built** with `csc.exe`, with no output.
- **The helper's tests against the TPM: 31 passed**, none skipped, in 13 seconds.
  Among them: proofs for all four addresses accepted by the lab's DPoP verifier;
  every refused request ends the helper; a helper built for other addresses is
  refused by the broker; a program that opens the key by its name is refused a
  signature; no key is left after a session; a second helper leaves a running
  helper's key alone; and a helper whose store is not the TPM's does not start,
  shown for each of its two start checks alone.
- **The broker's whole suite: 311 passed, 27 skipped**, each skip named: 19 need
  a Unix pseudo-terminal, 2 run the gateways' code, 1 is the Unix form of a
  Windows test, 1 needs the right to make symbolic links, and 4 are for a
  machine with no TPM.
- **Nine of nine deliberate mistakes in the helper were caught**, each built from
  a changed copy of the source and run against the TPM, the missing secret
  (W-TPM-9) among them.
- **Locking the screen ended the helper**: it printed
  `secure_signer_session_locked` and ended with exit code 1.

**The question the plan left open: a key can be deleted without its secret.**
The test that kills a helper and starts another passed: the second helper
deleted the first one's key, which it could only open by name. So keys left by a
killed helper are cleared, and the other side of it holds too: any program
running as the same user can delete a running session's key. That ends the
session and gives the program nothing. It is listed as a limitation.

## The second check, after the verifier's changes

The helper changed after the check above: a request's identifier is checked
letter by letter, and a request to stop prints nothing. Steps 1 to 5 are run
once more, at the branch's newest commit. Expected: step 3 says 49 passed, and
step 5 says 16 of 16 caught. Then one thing by hand, in `components\broker`:

```powershell
.env.native\secure-signer.exe
```

The helper waits and prints nothing. Press Ctrl-Z and then Enter: it ends and
prints nothing.

Result, 2026-12-13, at commit `a797337`: step 3 said 49 passed; step 5 said 16
of 16 caught. Step 4 said 329 passed, 27 skipped, 1 failed: in the part that
runs the suite again with other addresses, the new test that kills the helper's
parent started that parent without the run's addresses, so the client refused
the helper. A fault in the test; it had passed in the ordinary run. Fixed in
`02a1cf2` and run again on the laptop: 330 passed, 27 skipped. The exit by hand, in a
new window: the helper waited, and after Ctrl-Z and Enter ended with nothing
printed. In a window where a session had just been ended by the lock, Ctrl-Z
arrived as `^[[122;5u` and the helper refused that line with
`secure_signer_unavailable`, as it refuses any line that is not a request
([the live run](live-run.md) says why).
