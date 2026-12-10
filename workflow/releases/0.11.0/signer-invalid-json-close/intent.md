# Intent: signer-invalid-json-close

Release: 0.11.0 · Roadmap line: signer-invalid-json-close ·
Capability: Sender-constrained access

**Problem.** The broker talks to the Secure Enclave helper over a pipe, one line of
JSON each way. When the helper answers with a line the broker cannot read as one
JSON object, `HardwareProofClient.request` in `components/broker/hardware_signer.py`
lets the reader's error out without closing the helper. Every other bad answer (a
wrong ID, a missing member, no answer in five seconds) closes the helper first and
raises the client's one error, "Hardware signer unavailable". The reader's error is
of a different kind from the two the client catches, so it slips past. Two things
follow:

- The helper process, which holds the session's key, is left running until the
  broker exits. Since `broker-token-refresh` a session can last an hour.
- During sign-in the error is not the kind the sign-in code expects, so the browser
  tab gets a dropped connection instead of "Login failed".

Nothing is signed after such an answer and nothing reaches Keycloak; the broker
already ends the session. The verifier of `signer-failure-reporting` found this in
0.5.0.

**Why now.** Sessions now last up to an hour, which makes a helper left running
last longer, and the helper is asked during sign-in since `signer-keycloak-endpoint`.

**Success looks like.** Whatever the helper answers, a bad answer ends the same
way: the helper is closed at once, the caller gets the client's one error, and a
sign-in shows "Login failed".

**Constraints.** Key-handling code: its plan needs the owner's approval. The
hardware tests cannot run in CI, so the change must be proven with a stand-in
helper that can.
