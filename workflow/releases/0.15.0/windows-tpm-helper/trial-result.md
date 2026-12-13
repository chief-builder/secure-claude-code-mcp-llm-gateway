# What the trials showed

Two trials come before the plan (see the [spec](spec.md)): a probe of CI's Windows
machine, done, and the trial on the owner's Windows 11 laptop, not yet run.

## CI's Windows machine, 2026-12-13

Run twice on a throwaway branch (`probe-windows-tpm`, deleted afterwards), on
GitHub's `windows-latest` machine, with [tpm_trial.cs](tpm_trial.cs).

- **`csc.exe` is there.** `C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe`
  exists and compiled the trial program with exit code 0. CI can build the helper.
- **There is no TPM.** `Get-Tpm` says `TpmPresent: False`, and every attempt to
  make a key in the TPM-backed store was refused with `0x80090030`, "The device
  that is required by this cryptographic provider is not ready for use". CI can
  test that the helper refuses to start without a TPM, and nothing that needs a
  key. This is also what a person without a TPM will see.
- **The session's lock state can be read.** The numbers Windows returns put the
  lock flag at byte 16 of the answer, after four bytes of padding, not at byte
  12: `1 0 2 0 1 ...` is level 1, padding, session 2, state 0 (active), flag 1
  (unlocked). The input desktop was named `Default`. What both say on a locked
  screen is for the laptop to show.
- **The trial program runs to its end.** Pointed at Windows' software key store,
  only to exercise the code, it made an unnamed and a named P-256 key, signed in
  the 64-byte form, verified outside the store, counted and deleted its key.
  One thing to watch for on the laptop: the software store handed out a named
  key in its "opaque transport" form although the export policy was "none". On a
  TPM that form, if it is given at all, is wrapped by the TPM; the laptop's
  report will say.

## The owner's laptop

Not yet run. Steps: [tpm-trial.md](tpm-trial.md).
