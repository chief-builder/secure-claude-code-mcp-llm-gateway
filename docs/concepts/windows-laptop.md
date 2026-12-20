# The laptop side on Windows

The broker and Claude Code run natively on Windows 11, from PowerShell, with the
lab's servers on [one AWS host](servers-on-aws.md). This page shows what is the
same as on a Mac and what Windows does its own way. The commands are in
[A Windows laptop joining the AWS host](../../deploy/aws/README-windows.md).

Nothing on the server side knows which kind of laptop is calling. The tokens, the
DPoP proofs, the checks at both gateways and the boundary around Claude Code are
the ones in [One request, end to end](request-walkthrough.md).

```mermaid
flowchart LR
    subgraph laptop["The laptop: a Mac or a Windows 11 machine"]
        direction TB
        P["Person<br/>terminal or PowerShell"] --> B
        B["Broker<br/>the same broker.py"]
        B -->|"starts, with a throwaway token<br/>and the broker's loopback address"| C["Claude Code"]
        C -->|"model and tool requests,<br/>loopback only"| B
        KEY["Client key and session files<br/>private to the user"] -.-> B
        B <-->|"with --secure-signer:<br/>requests for proofs, on pipes"| S["Signing helper<br/>holds the DPoP key in hardware:<br/>Secure Enclave or TPM"]
    end
    B ==>|"SSH tunnels<br/>tokens bound to the session's DPoP key"| H["AWS host<br/>Keycloak, authorization server,<br/>both gateways, mocks"]
    classDef same fill:#3f3f46,stroke:#a1a1aa,color:#fff
    classDef differs fill:#7c2d12,stroke:#fb923c,color:#fff
    class P,B,C,H same
    class KEY,S differs
```

Grey is the same code doing the same thing. Orange is where the operating system
is asked a different question to reach the same answer.
[The whole lab in one picture](the-whole-lab.md) shows where the laptop side sits.

## What differs, and why

| | On a Mac | On Windows |
|---|---|---|
| "Private to the user", for the client key, its folder, the session's folder and the file with the session's secret | The file's owner is the user and its mode is `0600` (`0700` for a folder) | The owner is the user; the access list is the file's own, takes nothing from the folder above, and allows only the user, the system and the Administrators group |
| A link in place of the key or its folder | Refused: opened with "do not follow links" | Refused: a symbolic link, a junction or a second name for the file |
| Ending Claude Code and whatever it started | The broker signals Claude Code's process group | Claude Code is put in a job object before it runs, and Windows empties the job when the broker ends, however it ends |
| Hearing "stop" | Signals: Ctrl-C, `SIGTERM`, the terminal hanging up | Ctrl-C, Ctrl-Break, and Windows saying the window is closing. At a sign-out or a shutdown Windows still ends Claude Code, but the broker may get no chance to remove the session's folder |
| The terminal after an interactive session | The terminal's settings are saved and put back | The console's modes are saved and put back |
| Variables Claude Code is given | `PATH`, `HOME` and a few more | The ones a Windows program cannot start without, such as `SystemRoot` and `USERPROFILE`; still none of the person's Claude or AWS settings |
| The DPoP key in hardware | `--secure-signer`, in the Secure Enclave. The key has no name; only the helper holds it | `--secure-signer`, in the Trusted Platform Module (TPM). The key has a name in the user's key store, so it is made with a secret that only the helper has |
| Waiting for the helper's answer | The broker waits on the helper's pipe | Windows cannot wait on a pipe that way: a thread reads it and the broker waits on what was read |
| Closing the helper | Stopped at once: its key is gone with it | Its input is ended first, so that it can delete its key from the store; stopped by force only after two seconds |

## The rule for a private file

```mermaid
flowchart TD
    S["A file or folder to trust"] --> O{"Owned by<br/>the user?"}
    O -- no --> R["Refused"]
    O -- yes --> L{"Has an access list of its own,<br/>taking nothing from above?"}
    L -- no --> R
    L -- yes --> E{"Does any entry allow<br/>someone other than the user,<br/>the system or Administrators?"}
    E -- yes --> R
    E -- no --> A["Accepted"]
    classDef bad fill:#7f1d1d,stroke:#f87171,color:#fff
    classDef good fill:#14532d,stroke:#4ade80,color:#fff
    class R bad
    class A good
```

The rule is one small function, `private_to` in
[`windows_private.py`](../../components/oauth-as/windows_private.py), tested on
every machine with generated access lists. Around it is a thin layer that asks
Windows about a real file through the handle it then reads from, so the file
that was checked is the file that is read. That layer runs only on Windows, and
its tests run in the Windows job of CI.

An entry that denies someone is accepted: it takes access away. The system and
the Administrators group are accepted because an administrator of the machine
can take any file regardless; the list says so openly instead of pretending
otherwise. This is the owner's choice, made on 2026-12-12.

## What was tried

The Windows job in CI runs the broker's tests and the private-file tests on
every push, on Python 3.12 and 3.14, and then makes each Windows check fail on
purpose to show its test notices
([the list](../../workflow/verification/properties/mutants-windows.toml)).
The tests that need a Unix terminal are skipped there by name.

## The key in the TPM

```mermaid
sequenceDiagram
    participant B as Broker
    participant H as Helper (TpmSigner)
    participant K as Windows key store,<br/>in front of the TPM
    B->>H: start
    H->>K: delete keys left by helpers that are gone
    H->>K: make a P-256 key, with a name and a random secret
    K-->>H: public key
    Note over H: checks: the store is the TPM's,<br/>the key cannot be exported,<br/>a signature verifies
    B->>H: public key? which addresses?
    H-->>B: the key, the four addresses
    loop each request
        B->>H: a proof for this address, nonce and token
        Note over H: the screen is unlocked,<br/>the address is on the list
        H->>K: sign, with the secret
        K-->>H: signature
        H-->>B: the DPoP proof
    end
    B->>H: end of input
    H->>K: delete the key
```

The secret is what makes the named key the helper's alone: another program of
the same user can open the key by its name and is refused a signature. The
helper's page has
[what a TPM gives and where it differs from the Secure Enclave](../../components/broker/native/README.md#a-tpm-held-key-and-a-secure-enclave-one).

CI's Windows machine has no TPM. It builds the helper, shows that it refuses to
start there, and runs the helper's tests and
[its list of deliberate mistakes](../../workflow/verification/properties/mutants-tpm.toml)
against a variant that the tests build from the helper's source, with the key in
Windows' software key store. What only a TPM shows (the secret, the checks at
start, the lock) was run on a Windows 11 laptop on 2026-12-13.
