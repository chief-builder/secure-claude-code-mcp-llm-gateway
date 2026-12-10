# Intent: signer-keycloak-endpoint

Release: 0.11.0 · Roadmap line: signer-keycloak-endpoint ·
Capability: Sender-constrained access (and, in the capability map, "The Keycloak
sign-in itself bound to the DPoP key" under Sign-in and token issuance)

**Problem.** The lab binds the tokens of its own authorization server and gateways
to a key the laptop holds (DPoP, RFC 9449), but the sign-in at Keycloak is not bound
to anything: Keycloak gives its tokens to whoever redeems the sign-in code. That has
been acceptable because Keycloak's tokens are used once, within seconds. The next
task, `broker-token-refresh`, keeps a Keycloak refresh token for up to an hour so a
session can outlast five minutes. A refresh token that anyone holding it can use is
the weakness this project exists to remove, so the owner decided on 2026-12-09
([decision 0005](../../../decisions/0005-sessions-renewed-with-a-key-bound-keycloak-refresh-token.md))
that it must be bound to the same key.

**Why now.** It comes before `broker-token-refresh` because that task's refresh
token is only as good as this binding. Doing it first also keeps the change to the
Secure Enclave helper, which is key-handling code, in a task of its own.

**Success looks like.** Every sign-in at the lab's Keycloak carries a proof from the
session's key, Keycloak refuses a sign-in that carries none, and what Keycloak
issues names that key. With the hardware key, the proof comes from the Secure
Enclave helper. The lab otherwise behaves as it does today: a session still ends
after five minutes.

**Constraints.** The helper and the sign-in code are key and token handling, so the
plan needs the owner's approval, each changed check is shown to be tested by
breaking it on purpose, and the task closes with a live lab run. The helper's
hardware tests do not run in CI; they are run on this Mac.
