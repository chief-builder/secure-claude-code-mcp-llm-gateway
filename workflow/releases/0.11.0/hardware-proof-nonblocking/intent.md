# Intent: hardware-proof-nonblocking

Release: 0.11.0 · Roadmap line: hardware-proof-nonblocking ·
Capability: Local credential broker

**Problem.** For every request it sends to a gateway, the broker asks its signer
for a DPoP proof. With the Secure Enclave helper that is a question on a pipe and a
wait for the answer of up to five seconds. The wait is a blocking call made on the
broker's event loop, the one thread that does everything else: it reads Claude
Code's other requests, relays replies, watches for a caller who has left, watches
the helper, counts down the session and renews its tokens. While one proof is
waited for, none of that happens. A proof usually takes a few milliseconds, so it
rarely shows. When the helper is slow, the whole broker stands still for as long
as it takes.

Two places ask this way, both in `components/broker/broker.py`: `open_upstream`
for a model request and `forward_mcp` for a tool call. The sign-in happens before
the event loop starts, and a renewal already runs on a thread of its own.

**Why now.** An interactive session sends requests side by side and lasts up to an
hour, with a renewal task that must look at the clock about once a second. Filed
in 0.5.0, when a session was one prompt.

**Success looks like.** While a proof is being waited for, the broker goes on doing
everything else. Nothing about what is signed, when, or with which token changes.

**Constraints.** Next to key handling and on the broker's local side: the plan
needs the owner's approval. Waiting somewhere else opens a gap between asking for
a proof and using it, in which the session's tokens can be replaced or the session
can end; the change must say what happens in that gap and test it.
