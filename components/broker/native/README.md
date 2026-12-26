# The signing helpers

With `--secure-signer` the broker keeps no DPoP key. It starts a small native
program, the helper, which makes the session's key in the machine's hardware and
signs with it. On a Mac that is the Secure Enclave (`SecureSigner.swift`), below;
[on Windows, the TPM](#on-windows-the-tpm) (`TpmSigner.cs`). Both speak the same
lines to the broker and sign for the same four addresses.

## On a Mac: the Secure Enclave

From the broker directory, build with Apple's installed command-line tools. The
script runs `swiftc` on `SecureSigner.swift`.

```sh
mkdir -p .env.native
uv run python native/build_signer.py -o .env.native/secure-signer
```

Run the [broker command](../README.md#run-it) with this additional option.

```sh
--secure-signer "$PWD/.env.native/secure-signer"
```

The selected hardware profile creates a new session key and fails on
unavailable hardware or signing errors. The helper uses only inherited
pipes. Its private-key reference stays in the Swift process. Startup checks
that public verification succeeds and the supported raw private-key export
API fails. The Python broker receives the public JWK and completed proofs.

The helper signs for four addresses, written into the program, and ends the
session on a request for any other. The broker asks it which they are before the
sign-in and stops if they are not its own. For a lab
[on other addresses](../../../docs/other-addresses.md#with-the-secure-enclave-signer),
build the helper with `native/build_signer.py --addresses FILE`. The default ones:

| Address | A token in the request |
|---|---|
| `https://127.0.0.1:8080/realms/claude-security-lab/protocol/openid-connect/token` (Keycloak, at sign-in) | must be absent |
| `https://127.0.0.1:8081/token` (authorization server) | must be absent |
| `https://127.0.0.1:8082/v1/messages` (model gateway) | must be present; its hash goes into the proof |
| `https://127.0.0.1:8083/mcp` (MCP gateway) | must be present; its hash goes into the proof |

The helper cannot read a token or tell a model token from an MCP token; it hashes
what it is given. The gateways check that the token is for their address and
bound to this key.

To run the hardware and broker tests, use the broker's Python environment.

```sh
SECURE_SIGNER_TEST_BINARY="$PWD/.env.native/secure-signer" \
  uv run python -m pytest -q
```

The helper polls the current console-session dictionary every 250 ms and
before signing. On this Mac, the lock field is absent while unlocked. It
requires an active, completed console login, treats an explicit lock flag
as locked, and exits on lock or unavailable session information. A
physical lock and unlock was checked during acceptance; see the
[verification record](../../../docs/component-07/verification.md). The polling
interval leaves a small observation window.
The native program currently uses an unsigned local lab build. Production
requires a separate signed deployment and caller-authorization review.

## On Windows: the TPM

`TpmSigner.cs` keeps the session's key in the laptop's Trusted Platform Module
(TPM), through the key store Windows puts in front of it (the "Microsoft Platform
Crypto Provider"). It is C#, built with the compiler that is part of Windows 11,
so nothing is installed. From the broker directory, in PowerShell:

```powershell
New-Item -ItemType Directory -Force .env.native | Out-Null
uv run python native\build_signer.py -o .env.native\secure-signer.exe
```

Give the broker `--secure-signer "$PWD\.env.native\secure-signer.exe"`; the whole
procedure is in
[A Windows laptop joining the AWS hosts](../../../deploy/aws/README-windows.md#the-key-in-the-tpm).
For a lab on other addresses, add `--addresses FILE` to the build, as on a Mac.

At start the helper makes a P-256 key and checks three things before it answers
anything: that the key store names a TPM as its platform, that the private key is
refused in every export form, and that a signature it makes verifies. If one
fails, or the laptop has no usable TPM, it prints `secure_signer_unavailable` and
the broker starts no session. It never falls back to a software key.

To run the hardware tests on a laptop with a TPM:

```powershell
$env:SECURE_SIGNER_TEST_BINARY = "$PWD\.env.native\secure-signer.exe"
uv run python -m pytest -q tests\test_hardware_signer.py
```

CI's Windows machine has no TPM. There the tests build a variant of the helper's
source that keeps its key in Windows' software key store
([`tests/tpm_tools.py`](../tests/tpm_tools.py)), which exercises the reading of
requests and the handling of keys on every push. The helper a person builds has
no such mode.

### A TPM-held key and a Secure Enclave one

Both give the same main thing: the private key is made in hardware and cannot be
copied off the machine. Neither decides who may use it. They differ in how the
key is kept.

| | Mac, Secure Enclave | Windows, TPM |
|---|---|---|
| Where the key is between signatures | Nowhere a name reaches: only the helper process holds a reference to it | In the user's key store, under a name that starts `secure-claude-lab-session-`. Windows' TPM store makes no key without a name |
| Who can sign with it | The helper | The helper. The key is made with a random secret that exists only in the helper's memory; a program that opens the key by its name, and has no secret to give, is refused a signature. A wrong secret was not tried: a TPM counts those |
| When the session ends | The key is gone with the helper | The helper deletes the key as it ends. A key left by a helper that was stopped by force is deleted by the next helper to start |
| What another program of the same user can do to it | Stop the helper | Stop the helper, or delete the key from the store, which ends the session and gives the program nothing |
| A locked screen | The helper checks, and the key is made with the attribute "usable while this Mac is unlocked". What was tried is the helper ending on a lock | The helper checks, four times a second and before each signature. The TPM itself signs on a locked screen, as a trial showed; nothing stands behind the helper's check |
| After the session, for a program that read the helper's memory during it | Nothing: the key is gone | Possibly the key, on this laptop only. Windows keeps a TPM key as a file that only this TPM can open. A program that copied that file during the session, and read the secret from the helper's memory, could put the file back after the helper deleted the key. Not tried; it follows from how the store keeps keys |

The same on both: the helper is an unsigned local build and signs for whoever
starts it; the key cannot be used on another machine; and the servers cannot
tell a hardware-held key from a software one. A signature takes about 35
milliseconds on the Windows laptop it was tried on.

Tried on one Windows 11 laptop with a TPM 2.0 made by Intel, on 2026-12-13
([the trials](../../../workflow/releases/0.15.0/windows-tpm-helper/trial-result.md),
[the tests on the laptop](../../../workflow/releases/0.15.0/windows-tpm-helper/laptop-check.md)).
Windows 10, Windows on ARM and other makers' TPMs were not tried.
