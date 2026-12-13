# Spec: windows-tpm-helper

Consumes: [intent.md](intent.md)
Status: **approved** by the owner on 2026-12-13

## Decided before this spec

By the owner, on 2026-12-13:

- **Language and toolchain.** The helper is C#, built with `csc.exe` from the .NET
  Framework that ships with Windows 11. A reader installs nothing, as with
  `swiftc` on a Mac. The cost: an older C# dialect, and the JSON reading and
  writing is written by hand.
- **Screen lock.** The helper refuses to sign and exits when the screen is locked,
  as the Mac's helper does. On Windows this is the helper's own check; nothing in
  the TPM stands behind it, and the documentation says so.

## To confirm first, by trying

Done on 2026-12-13: see [what the trials showed](trial-result.md).

These are facts about machines, not choices. The plan is written after they are
known, and a "no" to any of them comes back to the owner before anything is built.

On the owner's Windows 11 laptop, with blocks to paste into PowerShell (no lab, no
AWS, no lab key):

1. `csc.exe` is present and compiles a small program that uses Windows' key
   storage interface.
2. The TPM-backed key store (the "Microsoft Platform Crypto Provider") makes a
   P-256 signing key, refuses to export its private part, and its signature
   checks out against the public key in the 64-byte form a DPoP proof needs.
3. Whether that store makes a key with no name, which is gone when the program
   ends, or only a named key that stays in the store until it is deleted.
4. How long one signature takes. The broker's client waits five seconds.
5. The program can tell a locked screen from an unlocked one.

In CI, with a throwaway branch: whether the Windows machine there has `csc.exe`,
and whether it has a usable TPM. This decides how much of the helper CI can test.

## Behavior

**Building.** `native/build_signer.py`, run on Windows, builds
`native/TpmSigner.cs` with `csc.exe` into the path given by `-o`. With
`--addresses FILE` the helper is built for that file's addresses, as on a Mac. On
a Mac the script does what it does today.

**Starting.** On Windows the broker accepts `--secure-signer PATH`. It starts the
helper, asks for its public key and for the addresses it signs for, and refuses to
start a session if either answer is wrong, with the messages it gives on a Mac.
The audit line is `hardware_signer_selected`, as on a Mac.

**The key.** One P-256 key per session, made in the TPM-backed key store when the
helper starts. At start the helper checks that the store really is the TPM-backed
one, that exporting the private key is refused, and that a signature it makes
verifies. If any of these fails, or the machine has no usable TPM, the helper
prints `secure_signer_unavailable` and exits, and the broker starts no session.
There is no fallback to a software key: a person who wants the software key
leaves the option out.

**Only the helper can use the key.** Added on 2026-12-13, after the trials. The
laptop's key store keeps only named keys, and a named key can be opened by any
program running as the same user. So the helper makes the key with a random
secret that exists only in the helper's memory: never written to a file, the
pipes or the error output. A program that opens the key by its name cannot sign
with it. This is not a PIN and asks nothing of the person.

**The key's end.** The laptop's TPM-backed store keeps only named keys (see
[the trials](trial-result.md)). The helper gives the key a random name under a
fixed prefix and deletes it as it exits. At start it deletes keys under that
prefix left by a helper that was killed, and never the key of a helper that is
still running.

**Signing.** The helper answers the three requests the Secure Enclave helper
answers (`public`, `addresses`, `proof`) with the same members, the same limits
(a request of at most 24,576 bytes, a nonce of 1 to 256 printable characters, a
token of at most 16,384 ASCII characters) and the same strictness: one JSON
object per line in the exact form the broker writes, no member it does not know,
no address outside its list, a token only for the two gateway addresses and
always for those. Any request it refuses ends the helper, and so the session. A
proof it makes is accepted by the lab's own DPoP verifier.

**Screen lock.** The helper checks that the session is unlocked when it starts,
before each signature, and four times a second. When the session is locked, or
it cannot tell, it prints `secure_signer_session_locked` and exits.

**The broker's client.** `hardware_signer.py` waits for the helper's answer in a
way that works on Windows pipes, with the same five-second limit and the same
16,384-byte limit on an answer. On a Mac its behavior does not change.

**The helper's lifetime.** The helper ends when the broker closes it, and when
the broker is killed or the PowerShell window is closed.

## Scope

- `components/broker/native/TpmSigner.cs` and the Windows path in
  `native/build_signer.py`.
- The Windows way of waiting in `components/broker/hardware_signer.py`, and the
  removal of the refusal of `--secure-signer` on Windows in `broker.py`.
- Tests: the stand-in helper tests run on Windows in CI; the hardware tests run
  against the real helper on the owner's laptop; CI builds the helper so that a
  compile error fails the job.
- The list of deliberate mistakes for the checks this task adds or changes.
- Documentation: the Windows page (`deploy/aws/README-windows.md`), the helper's
  README, the root README's table and Known limitations with their detail in
  `docs/limitations.md`, and the Windows laptop diagram in `docs/concepts/`.
  One section compares a TPM-held key with a Secure Enclave one.
- A live run on the owner's Windows 11 laptop against an AWS host, recorded in
  this folder. It also runs a fixed prompt with `--text-only` from Windows, left
  over from 0.14.0.

## Non-goals

- A PIN, Windows Hello or any other consent for each session or each signature.
  The Mac has none either; it is part of the backlog line about signing the
  helper.
- Signing the helper's executable, or the helper checking who started it. As on a
  Mac, the helper signs for whoever starts it. Listed as a limitation.
- Proof to the server that the key is in a TPM (attestation). The server cannot
  tell a TPM-held key from a software one, as it cannot on a Mac.
- A software key store as a fallback or a test mode inside the helper. A switch
  that makes the helper use a weaker store is a way to weaken it.
- Windows 10, Windows on ARM, PowerShell 7 and `cmd.exe`: not tried, and said so.
- The two loose ends in the helper client and the proof made for a caller who has
  left, both on the backlog. This task changes how the client waits and nothing
  else in it.
- The other items of `windows-broker-loose-ends`.
- Any change to the Mac's helper or to server code.

## Other requirements

- Claude Code never receives the key, a proof or a gateway token, as today. The
  helper uses only the pipes the broker gives it; it opens no file and no
  network connection, and writes no token, nonce or proof to its error output.
- Every check the helper or the client makes is shown able to fail: weaken it,
  see a test fail, restore it. Where a check can only be tested with a TPM, that
  is done on the owner's laptop and the record says so.
- No new dependency for the Python code. The helper uses only what the .NET
  Framework in Windows 11 provides.
- Structures handed to Windows from Python, if any are needed, are tested in the
  accepting case on Windows, not only the refusals.

## Acceptance criteria

- [ ] The trial's five answers and the CI probe's two are recorded in this folder
      before the plan is written.
- [ ] On the owner's laptop, `native/build_signer.py -o PATH` produces a helper
      with nothing installed beyond what 0.14.0's Windows page asks for.
- [ ] On the owner's laptop, with `SECURE_SIGNER_TEST_BINARY` set, the hardware
      tests pass against the TPM: proofs verify, each refused request ends the
      helper, a helper built for other addresses is refused by the broker.
- [ ] A test shows the private key cannot be exported, and that the helper exits
      rather than sign when the key store is not the TPM-backed one.
- [ ] On the owner's laptop, a test opens the running helper's key by its name,
      without the secret, and is refused a signature.
- [ ] Locking the screen during a session ends it; checked by hand in the live
      run.
- [ ] After a session ends, and after the helper is killed, no key of this lab is
      left in the key store; checked on the owner's laptop.
- [ ] In CI on Windows the stand-in helper tests run and pass, the helper
      compiles, and every skip names its reason.
- [ ] Every deliberate mistake in the Windows list and the main list is caught,
      after the lists are rerun whole.
- [ ] On a Mac: the broker's suite passes, and the 22 hardware tests pass against
      the real Secure Enclave with a freshly built helper.
- [ ] The broker's suite passes on Linux with Python 3.12 in a container, since
      the client starts and waits for a process.
- [ ] Live, from the Windows laptop with `--secure-signer`, against an AWS host:
      sign-in, token exchange, a model request, a tool list and call, a session
      that outlasts one renewal, and a fixed prompt with `--text-only`. The
      host's logs show the proofs accepted.
- [ ] The Windows page tells a person how to build and use the helper, in blocks
      that were pasted into Windows PowerShell 5.1 as written.
- [ ] The documentation compares the TPM-held key with the Secure Enclave one,
      and each limitation has its line in the root README and its detail in
      `docs/limitations.md`.
- [ ] An independent verifier pass is made before the pull request and its
      findings are answered in this folder.

## Open questions

None for the owner now. The trial's answers may raise one: if the key store keeps
only named keys, or a signature takes longer than a second or two, the owner hears
it with the plan.
