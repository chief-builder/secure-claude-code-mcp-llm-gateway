# The Windows trial, step by step

Commands to copy into PowerShell on the Windows laptop, one block at a time. The
trial finds out whether Claude Code on Windows obeys the settings the broker gives
it. It uses no lab, no key and no AWS.

Needs `uv` and Claude Code, both installed already on 2026-12-12.

1. Make an empty folder and go into it:

   ```powershell
   mkdir $HOME\broker-trial
   cd $HOME\broker-trial
   ```

2. Download the trial script. It prints nothing when it works:

   ```powershell
   Invoke-WebRequest -OutFile windows_trial.py https://raw.githubusercontent.com/chief-builder/secure-claude-code-mcp-llm-gateway/windows-broker-software-key/workflow/releases/0.14.0/windows-broker-software-key/windows_trial.py
   ```

3. Run it and keep the report in a file as well as on the screen. It takes one to
   five minutes:

   ```powershell
   uv run --python 3.14 python windows_trial.py | Tee-Object report.txt
   ```

   If Windows Firewall asks about Python, choose Cancel: the trial listens on
   `127.0.0.1` only. A run that fails or stops after 90 seconds is a result; let it
   go on to the next.

4. Open the report, read it, and copy it:

   ```powershell
   notepad report.txt
   ```

   It holds no token and no file's content. It can hold your Windows user name
   inside a path, so blank out what you do not want to share.
