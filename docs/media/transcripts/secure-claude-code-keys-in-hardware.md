# Transcript: Keys held in hardware: Mac and Windows

The narration of [the video](https://chief-builder.github.io/explainers/secure-claude-code/keys-in-hardware/), word for word. It describes release 0.19.0.

A token tied to a key is only as safe as the key. If the key is a number in a program's memory, a debugger can copy it out. The lab tried this on its own software key, and it worked.

So the lab can keep the key where it cannot be copied from: the security chip in the laptop. On a Mac, that is the Secure Enclave. On Windows, the TPM. The chip makes the key, signs with it, and never gives it out.

The broker does not talk to the chip. A small program, the signing helper, does. It answers three questions. What is the public key? Which addresses do you sign for? And: sign a proof for this address. There is no question that returns the private key.

And the helper never signs what it is handed. The broker names an address, and the helper writes the whole proof itself. It does so only for four addresses that are built into it: the lab's own servers. So a program that reaches the helper gets nothing it can use anywhere else.

The helper is strict. One bad request, and it stops, and the key is gone with it. It also watches the screen. Lock the laptop, and the session ends. Each key lives for one session, and is never reused.

The two laptops differ in how the key is kept. On a Mac, the key has no name. Only the helper's process can reach it, and it disappears with that process.

On Windows, the TPM's key store needs a name for every key. So the helper makes the key with a random secret that only its own memory holds. Another program can find the key by its name, but without the secret, it is refused a signature. When the session ends, the helper deletes the key.

To the servers, the two look exactly the same. The token, the proof, and every check at the gateway are identical.

Now, what this does not give you. Hardware decides where the key lives, not who may use it: another program running as you can still ask for signatures while the session lasts. No server can tell a hardware key from a software one. Both helpers are unsigned local builds. And the broker's own client key is still a file on the laptop.

How was it checked? The broker's side is tested everywhere, with a stand-in helper. The real helpers were run on a real Mac, and on one Windows 11 laptop. The screen lock was tried by hand.

A key made in the chip, used for one session, and never copied off the machine.
