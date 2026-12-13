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

## The owner's laptop, 2026-12-13

Run by the owner on the Windows 11 laptop, by the steps in
[tpm-trial.md](tpm-trial.md). The TPM is version 2.0, made by Intel (`INTC`).

1. **`csc.exe` is there** and built the program.
2. **The TPM-backed store makes a P-256 signing key and keeps it.** Export of the
   private key was refused in all four forms, the "opaque transport" form among
   them. A signature is 64 bytes, verifies outside the store, and stops
   verifying when one bit is changed. (The store reports the key's size as 0;
   the public key has the right 72 bytes.)
3. **A key must have a name.** A key with no name was refused ("Invalid flags
   specified", `0x80090009`). A named key is not gone when the program ends: it
   stays in the user's part of the store until it is deleted. Deleting worked,
   and the count of keys went from 1 to 0.
4. **A signature takes about 35 milliseconds**, 58 at the slowest of ten. The
   client's five-second limit is ample.
5. **A locked screen can be told, by one of the two ways tried.** The session's
   lock flag (byte 16 of the session's information) went from 1 to 0 within the
   second the screen was locked and back to 1 when the owner signed in again.
   The name of the input desktop is no use: it read `Default` for most of the
   locked time and failed only around the two changes.
6. **The TPM signs while the screen is locked.** All 40 signatures were made,
   17 of them on a locked screen. Refusing on lock is the helper's doing alone.

**What a named key means.** On a Mac the session's key has no name and only the
helper process holds a way to use it. On Windows the key sits in the user's key
store under a name, and any program running as the same user can list the
store, open the key by its name and have the TPM sign with it, without going
near the helper, for as long as the session lasts. It still cannot be copied,
and it is deleted at the session's end. The second trial,
below, shows the cure: a key made with a secret that only the helper knows.

## The second trial on the owner's laptop, 2026-12-13

Run by the owner, by the steps in [tpm-trial-2.md](tpm-trial-2.md), with
[tpm_trial_2.cs](tpm_trial_2.cs). The question: can a key be made with a secret,
so that a program which does not know it cannot sign? **Yes.**

- The store made a key with a random secret given at creation.
- The handle that made the key signed, and the signature verified.
- A second handle, opened by the key's name with no secret and told to show no
  window, was **refused** (`0x80090022`: the store would have had to ask a
  person for the secret). It was refused in 0 milliseconds, by the key store,
  before the TPM was asked; so it was not one of the TPM's counted attempts.
  A program that lets Windows show its window gets a prompt for a secret no
  person knows.
- A third handle, opened by name and given the secret, signed.
- Ten signatures with the secret: 32 milliseconds on average, 47 at the slowest.
- The handle that made the key deleted it.

Not shown by either trial: whether a handle opened by name *without* the secret
can delete the key. The helper needs that to clear a key left by a helper that
was killed, and another program could use it to end a session. The plan's first
run on the laptop finds out.

CI's machine could say nothing here: it has no TPM, and Windows' software key
store refuses a secret given this way ("not supported"); there the program was
run without one, only to show that it reaches its end.

**Also for the plan.** Clearing keys left by a killed helper must not delete the
key of a session that is running in another window; the key's name has to say
which helper made it.
