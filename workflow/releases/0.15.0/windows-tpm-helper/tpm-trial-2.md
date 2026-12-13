# The second TPM trial, step by step

The first trial showed that a key in the laptop's Trusted Platform Module (TPM)
must have a name, and so can be opened by any program running as the same user
(see [the results](trial-result.md)). This one finds out whether a key can be
made with a secret, so that a program that does not know the secret cannot sign
with it. It takes a few seconds, asks nothing of you, and installs nothing.

What it does: it builds one small program, [tpm_trial_2.cs](tpm_trial_2.cs),
makes one throwaway key with a random secret, tries to sign with and without the
secret, and deletes the key. It asks the TPM to sign without the secret once. A
TPM counts refused attempts and makes callers wait after 32 of them; this is one.

1. Go into the folder of the first trial:

   ```powershell
   cd $HOME\tpm-trial
   ```

2. Download the program's source. It prints nothing when it works:

   ```powershell
   Invoke-WebRequest -OutFile tpm_trial_2.cs https://raw.githubusercontent.com/chief-builder/secure-claude-code-mcp-llm-gateway/windows-tpm-helper/workflow/releases/0.15.0/windows-tpm-helper/tpm_trial_2.cs
   ```

3. Build it. It prints nothing when it works:

   ```powershell
   & "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /out:tpm_trial_2.exe tpm_trial_2.cs
   ```

4. Run it and keep the report:

   ```powershell
   .\tpm_trial_2.exe | Tee-Object report2.txt
   ```

   No window should appear. If Windows does ask for a PIN or a password,
   choose Cancel: that is a result too.

5. Open the report and copy it:

   ```powershell
   notepad report2.txt
   ```

   It holds no key and no secret.
