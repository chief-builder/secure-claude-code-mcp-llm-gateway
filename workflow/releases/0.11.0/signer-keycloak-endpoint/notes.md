# Notes: signer-keycloak-endpoint

**Next action.** Spec and plan are approved (owner, 2026-12-09). Continue at the
first unit in `plan.md` that is not done.

**Done so far.**

- 2026-12-09: the owner confirmed 0.11.0 as the roadmap listed it; the roadmap now
  shows it as the current release.
- 2026-12-09: probe against Keycloak 26.7.5, written up in
  [probe/README.md](probe/README.md). It also answers three questions that belong
  to `broker-token-refresh`: a refreshed ID token has no `nonce`; Keycloak replaces
  the refresh token at each use when the realm says so, and reuse ends the
  session; Keycloak enforces the session's length itself.

- 2026-12-09, unit 2: 17 live Keycloak tests passed (13 before, 4 new) against a
  fresh Keycloak 26.7.5 over HTTPS on port 8080, with a throwaway TLS folder at
  `~/scc-signer-keycloak-tls`. Keycloak accepts a proof that names the lab's real
  token address, so the plan's first risk did not happen. The four existing
  code-binding tests now send a valid proof; without one they would have passed
  for the wrong reason, refused for the missing proof.

- 2026-12-09, unit 4: the helper was built into `~/scc-signer-build` and all 20
  hardware tests passed (15 before, 5 new), on this Mac only. The whole broker
  suite with the helper: 195 passed, none skipped.

**Found while reading, for the plan.**

- Four places sign in: `login.py`, `lab_exchange.py run`, `lab_invoke.py` and the
  broker's `acquire`. Only the broker with `--secure-signer` has its key before
  the sign-in; `acquire` and `lab_invoke.py` make the software key afterwards.
- The software proof maker (`ProofClient`) lives in `components/gateway`, which
  `components/oauth-lab` cannot import. The sign-in code needs a way to be handed
  a proof maker, and a small one of its own for the commands with no session key.
- `Keycloak.redeem` does not refuse a reply that carries a refresh token; only the
  browser callback and `lab_exchange.py` refuse one. Decision 0005 says the
  sign-in code does. Left as it is: the next task turns refresh tokens on.
- The realm file is also what the AWS host imports, so the host rehearsal
  (`deploy/aws/rehearse.sh`) is worth one run although nothing under `deploy/aws`
  changes.

**Broken on purpose.** Each change was made, the suite run, and the file restored.

| Unit | What was broken | Tests that failed |
|---|---|---|
| 1 | `redeem` sends no `DPoP` header | `test_token_response` (both cases) |
| 1 | The token type check accepts `Bearer` again | `test_token_response` (both), `test_a_reply_that_is_not_bound_is_refused` (2 cases) |
| 1 | The token type check removed | `test_a_reply_that_is_not_bound_is_refused` (all 6 cases) |
| 1 | A signer's `ValueError` no longer becomes `LoginError` | `test_a_signer_that_fails_ends_the_sign_in_before_any_request` |
| 1 | The proof made for the authorization address instead of the token address | `test_token_response` (both cases) |
| 2 | The realm setting `dpop.bound.access.tokens` removed, Keycloak recreated | `test_live_sign_in_without_a_valid_proof_is_refused` (the case with no proof), live |
| 3 | The broker's `acquire` passes no key to the sign-in | `test_one_sign_in_is_exchanged_for_both_tokens` |
| 3 | The broker's `acquire` signs in with a second, different key | `test_one_sign_in_is_exchanged_for_both_tokens` |
| 3 | `lab_invoke.py` passes no key to the sign-in | `test_the_sign_in_is_signed_by_the_session_key_and_bearer_mode_has_none` (with `--dpop`) |
| 3 | `lab_invoke.py` signs in with a second key in both modes | the same test, both cases |
| 4 | Keycloak's address removed from the helper's list, helper rebuilt | `test_hardware_proofs_and_key_replacement`, hardware |
| 4 | The helper's entry for Keycloak's address changed to take a token, helper rebuilt | `test_hardware_proofs_and_key_replacement` and `test_rejected_helper_requests_end_session` (the Keycloak address with a token), hardware |
