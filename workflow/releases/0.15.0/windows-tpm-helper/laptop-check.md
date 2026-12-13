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

5. Show that the helper's checks can fail. Each of nine deliberate mistakes is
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
