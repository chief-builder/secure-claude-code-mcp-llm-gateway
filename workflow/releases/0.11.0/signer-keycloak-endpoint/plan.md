# Plan: signer-keycloak-endpoint

Consumes: [spec.md](spec.md)
Status: **approved** (owner, 2026-12-09)

**Design summary.**

*One new idea: the sign-in is handed something that can sign.* The `Keycloak` class
in `components/oauth-lab/oidc.py` takes a second, optional argument, `proof`: any
object with the method the lab's proof makers already have, `sign(endpoint)`, which
returns a DPoP proof for that address. `redeem` calls it once, for Keycloak's token
address, and sends the result in the `DPoP` header. Both existing proof makers fit
without change: the software one (`ProofClient` in `components/gateway`) and the
hardware one (`HardwareProofClient` in `components/broker`).

*When nothing is handed in, the sign-in makes its own key.* `oidc.py` gains a small
class, `SignInKey`: a P-256 key made in memory with the same `sign(endpoint)`
method. `Keycloak` uses one when `proof` is not given. That covers `login.py`,
`lab_exchange.py probe` and Bearer mode with no change to those callers.

*The callers that have a session key pass it.* The broker's `acquire` and
`lab_invoke.py` with `--dpop` make their proof maker before the sign-in, where
today they make it after, and pass it in. With `--secure-signer` the broker
already has it.

*A signer that fails during sign-in.* The hardware proof maker raises `ValueError`
when the helper dies or refuses. `redeem` turns that into the sign-in's own
`LoginError`, so the sign-in ends the way every other sign-in failure does, and
nothing is sent to Keycloak.

*The helper.* One more line in the `endpoints` table in `SecureSigner.swift`,
Keycloak's token address with `false` (no token hash). The existing code then
refuses a token for it. No other Swift changes.

Alternatives that lost:

- *Move `ProofClient` into `components/oauth-lab` and use it everywhere.* One proof
  maker in place of two, but it uses the thumbprint code in `components/oauth-as`,
  which `oauth-lab` cannot import, so it means rearranging accepted security
  modules. `SignInKey` repeats about ten lines of it. Accepted, and noted as debt
  if it grows.
- *Make `proof` a required argument.* A caller could then not forget the session
  key. But three callers have no session key and would each make a throwaway one
  themselves. The broker forgetting is covered by a test in unit 3, and in the
  next task a refresh with the wrong key fails closed.

No decision record: this follows decision 0005 and adds no structure of its own.

**Units.** Each unit is small, ends in a check, and is committed before the next.

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | Sign-in code. `oidc.py`: `SignInKey`; `Keycloak(client, proof=None)`; `redeem` sends the `DPoP` header and accepts token type `DPoP` only; a signer failure becomes `LoginError`. `ExchangeLogin` in `lab_exchange.py` passes the argument through. Offline tests in `test_login.py`. | The `oauth-lab`, `oauth-as`, `gateway` and `broker` suites pass. New tests: the header's proof verifies under the key and names `POST` and the token address; a `Bearer` reply is refused; a failing signer gives `LoginError` and no request. Broken on purpose, one test fails each: header left off; type check back to `Bearer`. | **done** |
| 2 | Realm. `realm.json` sets `dpop.bound.access.tokens` to `true`. Live tests in `test_keycloak_live.py`: a code redeemed without a proof is refused; with a proof it is accepted and the access token's `cnf.jkt` is the key's thumbprint. | A fresh TLS folder and a fresh Keycloak container; the live tests run with `LAB_TLS_DIR` set, all pass, count reported. Broken on purpose: the realm setting removed, Keycloak recreated, the "refused without a proof" test fails. This is the first time the real HTTPS address is used, so it is also the early signal for the address risk below. | **done** |
| 3 | Callers. The broker's `acquire` and `lab_invoke.py` make the proof maker first and pass it to the sign-in; Bearer mode passes none. Tests in `test_broker_mcp.py` (or beside it) and `test_lab_invoke.py`. | The `gateway` and `broker` suites pass. New tests: in the broker the object that signs for Keycloak is the one the tokens are bound to, with the software key and with a stand-in hardware client; `lab_invoke.py` with `--dpop` passes its key and without it passes none. Broken on purpose: `acquire` not passing the key. | **done** |
| 4 | Helper. `SecureSigner.swift` gains the address. Hardware tests in `test_hardware_signer.py`: a valid proof for the address; a token for it refused; an address one character off refused. `native/README.md` table updated. | The helper built on this Mac into a folder outside the repository; the hardware tests run with `SECURE_SIGNER_TEST_BINARY` set, all pass, count reported. Broken on purpose, helper rebuilt each time: the new line removed; the line changed to take a token. | **done** |
| 5 | Documents. A diagram in `docs/concepts/tokens-and-modes.md` showing the sign-in carrying a proof from the session key, and its token table corrected; the root `README.md`, `components/oauth-lab/README.md` and `docs/quickstart.md` where they describe the sign-in, including recreating Keycloak for a lab already running; the capability map line set to done. | `uv run python tools/check_docs.py` passes; the diagram is valid Mermaid. | **done** |
| 6 | Whole checks. | All seven suites, `uv run ruff check`, the docs check, `bash deploy/aws/rehearse.sh` (the AWS host imports the same realm file), and the three offline checks with the installed Claude Code. Skipped tests reported as skipped. | **done** |
| 7 | Live lab run on this Mac, from a fresh clone under the home folder, following `docs/quickstart.md`. The owner signs in three times. | The broker with the software key, the broker with the Secure Enclave key, and `lab_invoke.py` in Bearer mode each sign in and complete a request. Recorded in `live-run.md`. | **done** |
| 8 | Verifier pass and close. An independent verifier tries to refute the result; findings answered in `outcome.md` with the list of checks broken on purpose; lessons captured; roadmap row set to shipped; pull request opened. | The pull request's checks, every line read. The merge waits for the owner's word. | **done**, except the merge |

**Risks.**

- *Keycloak compares the proof's address with its own idea of its address.* The
  probe used HTTP on port 8090; the lab uses HTTPS on 8080 behind
  `--hostname=https://127.0.0.1:8080`. If they disagree, every sign-in is refused
  with `DPoP HTTP URL mismatch`. Signal: unit 2's first live test.
- *The hardware proof is asked for from the sign-in's callback thread.* The helper
  client already serializes requests with a lock, and nothing else asks during
  sign-in. Signal: unit 7's run with the Secure Enclave key.
- *Keycloak refuses a proof it has seen or thinks is old.* Each proof has a fresh
  identifier and the current time, as the lab's other proofs do. Signal: unit 2.
- *Test stand-ins assume the sign-in takes one argument* (`test_lab_invoke.py`,
  `test_broker_mcp.py`). They change with unit 3; a missed one fails loudly.
- *The AWS host.* Keycloak there imports the same realm file. Signal: unit 6's
  rehearsal. The release's closing run on AWS is the live proof, not this task.
