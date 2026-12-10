# Spec: signer-keycloak-endpoint

Consumes: [intent.md](intent.md) · Evidence: [probe/README.md](probe/README.md)
Status: **approved** (owner, 2026-12-09)

**Behavior.**

*Every sign-in at Keycloak carries a proof.* When the lab redeems the sign-in code
at Keycloak's token address, the request carries a DPoP proof (RFC 9449): signed
with ES256, naming the method `POST` and the address
`https://127.0.0.1:8080/realms/claude-security-lab/protocol/openid-connect/token`,
and carrying no token hash. In the broker the proof comes from the session's key,
the same key that the model token and the MCP token are then bound to: the software
key, or the Secure Enclave key when `--secure-signer` is given.

*Keycloak refuses a sign-in without one.* The lab's Keycloak client is set to
require DPoP (`dpop.bound.access.tokens`). The probe showed why the setting is
needed: without it Keycloak binds only when a proof happens to be sent, and a
sign-in that sends none gets tokens anyone can use.

*The sign-in code expects a bound reply.* Keycloak's reply now says token type
`DPoP`, and the sign-in code accepts that and nothing else; today it accepts only
`Bearer`. Its other checks of the reply and of the ID token are unchanged.

*The Secure Enclave helper signs for one more address.* Its fixed list of
addresses gains Keycloak's token address, as one that takes no token hash, like the
authorization server's. A request for it that carries a token is refused. Any other
address is refused as today.

*The sign-in paths that have no session key make one.* Three commands sign in
without a DPoP key today: the stand-alone sign-in (`login.py`), the token exchange
check (`lab_exchange.py probe`), and `lab_invoke.py` without `--dpop`, which is
Bearer mode. Each makes a software key in memory for its one sign-in and discards
it. Bearer mode stays what it is for: its gateway token is still a bearer token,
and the comparison it exists to show is unchanged.

*What does not change.* Refresh tokens stay switched off, so a session still ends
after five minutes. Keycloak's own access token is still discarded. Nothing new is
given to Claude Code, written to a file or logged.

*An existing lab.* Keycloak reads the realm file only when its container is first
created. A lab already running keeps the old setting. Corrected on 2026-12-10
after the verifier showed the first wording was wrong: the new sign-in code does
not notice, because that Keycloak still binds and answers `DPoP` when a proof is
sent; it just does not refuse a sign-in without one. The documents say so, and say
to remove and recreate Keycloak after updating.

**Scope.** `components/oauth-lab` (the realm file, the sign-in code, its tests and
live tests), the callers of the sign-in in `components/oauth-as`,
`components/gateway` and `components/broker`, the Swift helper and its client and
tests, the documents that list what the helper signs for or describe the sign-in,
and a diagram under `docs/concepts/`.

**Non-goals.**

- Refresh tokens, renewal, the one-hour limit and the authorization server's
  one-use rule: all `broker-token-refresh`.
- Binding the sign-in code itself to the key (the `dpop_jkt` request parameter).
  PKCE already ties the code to the program that started the sign-in. Not tried in
  the probe; accepted risk.
- Reading Keycloak's access token in the sign-in code to compare its key
  thumbprint. A client is not meant to read an access token, and the token is
  discarded. The live test reads it once, as evidence.
- Server nonces from Keycloak. Keycloak did not ask for one in the probe. If it
  ever does, the sign-in fails closed.
- Making Keycloak's address configuration instead of a constant. On the roadmap
  for a later release.

**Other requirements.**

- The helper is key-handling code and the sign-in code handles tokens: the plan
  needs the owner's approval before any code is written.
- Each changed or added check is shown to be tested by breaking it on purpose, and
  the task's record lists which were tried.
- The helper's hardware tests are run on this Mac with a freshly built helper and
  reported with their count; they do not run in CI.
- An independent verifier pass before the pull request.

**Acceptance criteria.**

- [x] Offline tests show that the request redeeming the sign-in code carries one
      `DPoP` header whose proof verifies under the session key and names `POST` and
      Keycloak's token address, for the broker and for `lab_invoke.py` with
      `--dpop`.
- [x] Offline tests show that in the broker the key that signs the Keycloak proof
      is the key the gateway tokens are bound to, with the software key and with a
      stand-in for the hardware helper.
- [x] Offline tests show that `login.py`, `lab_exchange.py probe` and `lab_invoke.py`
      without `--dpop` also send a valid proof, and that Bearer mode's gateway
      token and gateway request are as before.
- [x] Offline tests show that a Keycloak reply with token type `Bearer` is refused.
- [x] The live Keycloak tests (run with `LAB_TLS_DIR` set) show that Keycloak
      refuses a code redeemed without a proof, accepts one redeemed with a proof,
      and issues an access token whose `cnf.jkt` is that key's thumbprint.
- [x] The hardware tests (run with `SECURE_SIGNER_TEST_BINARY` set) show that the
      helper signs a valid proof for Keycloak's token address, refuses a request
      for it that carries a token, and still refuses an address not on its list.
- [x] Broken on purpose, each with at least one failing test, then restored: the
      proof left off the sign-in request; the `DPoP` token type check; the
      helper's new address removed; the helper's refusal of a token for that
      address; the realm setting.
- [x] A live lab run on this Mac, from a fresh clone, recorded in the task folder:
      the broker with the software key, the broker with the Secure Enclave key,
      and `lab_invoke.py` in Bearer mode each sign in and complete a request.
- [x] `docs/concepts/` has a diagram that shows the sign-in carrying a proof from
      the session key; the root `README.md`, the helper's `README.md` and the
      sign-in component's `README.md` describe the new behavior, including what to
      do with a lab that is already running.
- [x] All seven test suites, the linter and the docs check pass; the capability
      map line reads done.

**Open questions.** Two choices for the owner, both with a recommendation taken
above:

1. *Require a proof at Keycloak, or only accept one.* Taken: require. It costs the
   three commands above a throwaway key each. Only accepting one would leave them
   alone, but would let a sign-in without a proof receive an unbound refresh token
   once refresh tokens are on.
2. *Switch refresh tokens on here, or in `broker-token-refresh`.* Taken: there.
   This task then changes how the lab signs in and nothing about how long a
   session lasts, and each task stays small enough to check.
