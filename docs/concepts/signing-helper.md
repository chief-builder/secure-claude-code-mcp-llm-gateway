# The signing helper

With `--secure-signer`, the key that signs every [DPoP proof](../glossary.md#dpop-proof)
is not in the broker. It is in the laptop's hardware: the
[Secure Enclave](../glossary.md#secure-enclave) of a Mac or the
[TPM](../glossary.md#trusted-platform-module-tpm) of a Windows laptop. A small
program, the [signing helper](../glossary.md#signing-helper), is the only thing
that can ask the hardware to sign. This page shows how the broker talks to it,
what the helper will and will not sign, and how the key's life ends.

Building and running a helper is in
[its README](../../components/broker/native/README.md). Without
`--secure-signer` there is no helper: the broker keeps a software key in its own
memory.

## Three questions, one line each

The broker starts the helper as a child process and talks to it over the
child's input and output. A request is one line of JSON, and so is an answer.
The helper takes no arguments and understands three questions.

```mermaid
sequenceDiagram
    participant B as Broker
    participant H as Signing helper
    participant K as Secure Enclave or TPM
    B->>H: start (no arguments)
    H->>K: make a new key
    H->>H: check itself: no export, a test signature holds
    B->>H: public
    H-->>B: the public key
    B->>H: addresses
    H-->>B: the four addresses built into it
    Note over B: Not this lab's four addresses?<br/>Stop before anything is signed.
    loop every proof
        B->>H: proof: address, nonce, token
        H->>H: screen unlocked? address in the table?
        H->>K: sign
        H-->>B: the finished proof
    end
    B->>H: end the helper (on Windows: close its input first,<br/>so it can delete the key)
    H->>K: the key is gone
```

| Question | Sent with it | Answer |
|---|---|---|
| `public` | nothing | The public key, which the broker puts in its sign-in and which a token is tied to |
| `addresses` | nothing | The table of addresses the helper was built for |
| `proof` | the address, the server's latest nonce if any, and the token if the address takes one | A complete, signed proof |

There is no question that returns the private key, and none that signs
something the caller wrote.

## The helper writes the proof, not the broker

The broker never hands the helper a proof to sign. It names an address, and the
helper writes every part of the proof itself: the method (always `POST`), the
address, the time, a random identifier, the nonce, and the hash of the token.
So a program that reaches the helper can get a proof only for a request the
lab's own servers accept, never a signature over text of its choosing.

```mermaid
flowchart LR
    B["Broker sends<br/>address · nonce · token"] --> C0{"Screen unlocked?"}
    C0 -- no --> X["Helper stops.<br/>The session ends."]
    C0 -- yes --> C1{"Address in the<br/>built-in table?"}
    C1 -- no --> X
    C1 -- yes --> C2{"Nothing else in the request,<br/>and a nonce of the right form?"}
    C2 -- no --> X
    C2 -- yes --> C3{"Token given exactly<br/>when this address takes one?"}
    C3 -- no --> X
    C3 -- yes --> C4{"Screen still unlocked?"}
    C4 -- no --> X
    C4 -- yes --> S["Helper writes the proof,<br/>the hardware signs it,<br/>the helper checks the signature"]
    S --> R["Proof goes back to the broker"]
    classDef good fill:#14532d,stroke:#4ade80,color:#fff
    classDef bad fill:#7c2d12,stroke:#fb923c,color:#fff
    class S,R good
    class X bad
```

The table has four addresses, and it is compiled into the helper:

| Address | Takes a token |
|---|---|
| Keycloak's token address | no |
| The authorization server's token address | no |
| The model gateway | yes |
| The MCP gateway | yes |

The build script writes the table from the lab's
[addresses](addresses.md), so a lab on other addresses needs
[a helper built for them](../other-addresses.md). At start the broker asks the
helper for its table and compares it with its own. If they differ, the broker
stops with a line that says to build the helper again, before anything is
signed.

## One mistake ends the helper

The helper does not answer a bad request with an error and carry on. Any
request it refuses, or cannot read, makes it print one fixed word and end, and
the key ends with it. The broker treats a helper that has gone, or that takes
more than five seconds over an answer, the same way: the session is over, and
the broker stops with a line that says so. There is one line for a helper that
could not be started, one for a helper that failed during sign-in and one for a
helper that stopped during a session
([the lines](../broker-failure-points.md#what-the-broker-says-when-it-stops)).
[A worked example](when-a-request-fails.md#a-worked-example-the-signer-stops)
follows one such stop through the logs.

The helper also watches the screen. It looks at start, before each request,
before each signature, and four times a second in between. When the screen
locks it ends, so a session does not outlast a walk away from the laptop.

## One key for one session

The key is made when the helper starts and is never reused.

| | On a Mac | On Windows |
|---|---|---|
| Where the key is | The Secure Enclave | The TPM, through Windows' key store for it |
| Does the key have a name | No | Yes, in the user's key store, for the session |
| What guards its use | The helper's process is the only holder | A random secret that only the helper's memory holds |
| How it ends | With the helper's process | The helper deletes it as it ends; a later helper removes any left by one that was killed |
| Checked at start | The screen is unlocked, the Secure Enclave is there, export fails, a test signature holds | The screen is unlocked, the key really is in a TPM, export fails in every form, a test signature holds |
| Built with | The Swift compiler | The C# compiler that ships with Windows |

On Windows the TPM itself would sign on a locked screen; only the helper
refuses. [The comparison](../../components/broker/native/README.md#a-tpm-held-key-and-a-secure-enclave-one)
has more, and [the Windows page](windows-laptop.md) draws the TPM's part.

## What it does not give you

- **It decides where the key lives, not who may use it.** Another program
  running as you can use the broker, which asks the helper for it, or stop the
  helper.
- **No server can tell the difference.** A token tied to a hardware key looks
  the same as one tied to a software key.
- **Both helpers are unsigned local builds.** Nothing proves to the broker that
  the program it starts is the one in this repository. It checks the form of
  the public key and the addresses, and neither says who built the program.
- **The broker's client key is still a file** on the laptop, with or without a
  helper.

These are in the [known limitations](../limitations.md#who-can-get-a-key-or-a-token)
and the [threat model](../threat-model.md#someone-who-copies-the-key-to-another-machine).

## Where it is tested

| What | Tests | Runs where |
|---|---|---|
| The broker's side: what it sends, what it accepts back, a helper built for other addresses, a helper that stops | [`test_hardware_signer_stand_in.py`](../../components/broker/tests/test_hardware_signer_stand_in.py) and [`test_broker_signer_stops.py`](../../components/broker/tests/test_broker_signer_stops.py), with a stand-in helper | Everywhere, CI included |
| The real helper | [`test_hardware_signer.py`](../../components/broker/tests/test_hardware_signer.py) | Only with `SECURE_SIGNER_TEST_BINARY` set. With real hardware: the owner's Mac and Windows laptop. CI's Windows machine runs the same file against a variant of the Windows helper built for the software key store |
| The Windows helper refuses to start without a TPM | [`test_tpm_signer.py`](../../components/broker/tests/test_tpm_signer.py) | CI's Windows machine |

No test covers the screen lock; it was tried by hand on both laptops.
