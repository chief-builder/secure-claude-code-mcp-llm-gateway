# The TPM trial, step by step

Commands to copy into Windows PowerShell on the Windows laptop, one block at a
time. The trial finds out what the laptop's Trusted Platform Module (TPM) does
with a signing key, and whether a program can tell a locked screen. It uses no
lab, no lab key and no AWS, and installs nothing.

What it does: it builds one small program,
[tpm_trial.cs](tpm_trial.cs), with the compiler that is part of Windows. The
program makes one or two throwaway keys in the TPM, signs a few fixed words with
them, and deletes the keys. It takes about a minute, and for 40 seconds of that
it asks you to lock the screen and sign in again.

1. Make an empty folder and go into it:

   ```powershell
   mkdir $HOME\tpm-trial
   cd $HOME\tpm-trial
   ```

2. Download the program's source. It prints nothing when it works:

   ```powershell
   Invoke-WebRequest -OutFile tpm_trial.cs https://raw.githubusercontent.com/chief-builder/secure-claude-code-mcp-llm-gateway/windows-tpm-helper/workflow/releases/0.15.0/windows-tpm-helper/tpm_trial.cs
   ```

3. Build it. It prints nothing when it works; an error here is a result, so copy
   it:

   ```powershell
   & "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /out:tpm_trial.exe tpm_trial.cs
   ```

4. Run it and keep the report in a file as well as on the screen:

   ```powershell
   .\tpm_trial.exe | Tee-Object report.txt
   ```

   When it says so, lock the screen with the Windows key and L, wait about ten
   seconds, and sign in again. It goes on by itself for 40 seconds and then
   deletes its key.

5. Open the report, read it, and copy it:

   ```powershell
   notepad report.txt
   ```

   It holds no key and no name of any other key on the laptop. One line gives
   the TPM's maker and version.

Afterwards the folder can be deleted. If the program was stopped before it
finished, run it once more and let it end: a key whose name starts with
`secure-claude-lab-trial-` may otherwise stay in the TPM's key store.
