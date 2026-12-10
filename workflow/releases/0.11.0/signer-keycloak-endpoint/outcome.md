# Outcome: signer-keycloak-endpoint

Status: built and verified; waiting for the owner's word to merge the pull request.

## What was built

Every sign-in at the lab's Keycloak now carries a DPoP proof when the sign-in code
is redeemed, and the lab's Keycloak client is set to refuse a sign-in without one.

- `components/oauth-lab/oidc.py`: `Keycloak` is given the session's proof maker, or
  makes a key of its own for the one sign-in (`SignInKey`). `redeem` sends the proof
  and accepts only a reply of token type `DPoP`. A signer that fails with
  `ValueError` ends the sign-in before any request.
- `components/oauth-lab/realm.json`: `dpop.bound.access.tokens` is `true`.
- The broker's `acquire` and `lab_invoke.py` with `--dpop` make their proof maker
  before the sign-in and pass it. Bearer mode, `lab_exchange.py probe` and
  `login.py` pass none.
- `SecureSigner.swift`: Keycloak's token address is the fourth the helper signs
  for, with no token hash.
- Documents: a diagram in `docs/concepts/tokens-and-modes.md`, the request
  walkthrough, the glossary, three READMEs, the quickstart's troubleshooting table,
  and a new known limitation in the root `README.md`.

Refresh tokens are still off and a session still ends after five minutes.

## How it was verified

- Probe before the spec: [probe/README.md](probe/README.md).
- Live lab run and the checks of the whole: [live-run.md](live-run.md).
- After the verifier's findings, on 2026-12-10, offline: `oauth-lab` 44 passed and
  17 skipped; `gateway` 582 passed; `broker` 177 passed and 20 skipped; the linter
  and the docs check passed. The 17 live Keycloak tests and the 20 hardware tests
  were last run on 2026-12-09, by this task and again by the verifier; the changes
  since are tests and documents only, and none is a live or hardware test.

## Checks broken on purpose

Each change was made, the suite run, and the file restored.

| Unit | What was broken | Tests that failed |
|---|---|---|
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
| after the verifier | `ExchangeLogin` drops the proof it is given | `test_the_request_to_keycloak_carries_a_proof_from_the_right_key` (with `--dpop`), `test_the_request_to_keycloak_is_signed_by_the_key_the_tokens_are_bound_to` (both cases) |
| after the verifier | The broker replaces the sign-in's key after making it | `test_the_request_to_keycloak_is_signed_by_the_key_the_tokens_are_bound_to` (both cases) |
| after the verifier | The realm setting removed, offline | `test_the_realm_makes_keycloak_require_a_proof_and_issue_no_refresh_token` |

## The verifier's findings and the answers

The verifier found no path where a sign-in uses the wrong key and no security
hole. Its verdict was "holds with caveats".

1. **The spec and two documents said a lab left running fails until Keycloak is
   recreated. It does not.** A Keycloak with the old realm still binds and answers
   `DPoP` when a proof is sent; it only fails to refuse a sign-in without one, and
   nothing reports it. *Fixed:* the spec, `components/oauth-lab/README.md`, the
   quickstart's table and the root `README.md` now say what really happens. The
   probe's own table had shown this, and the spec was written against it anyway.
   Whether the broker should detect it is put to `broker-token-refresh` on the
   roadmap, where it starts to matter.
2. **Two acceptance criteria rested on tests that replaced the sign-in class with
   a stand-in.** Making the class drop the key, or the broker swap it, passed every
   suite. *Fixed:* two tests now run the real class against a stand-in Keycloak and
   check which key signed the request it received; both breaks now fail.
3. **The realm setting was guarded only by a live test that CI never runs.**
   *Fixed:* an offline test reads it from `realm.json`. The verifier also pointed
   out that the host rehearsal does not start Keycloak, so the plan's reason for
   running it was wrong; `live-run.md` says what the rehearsal does and does not
   show.
4. **Stale documents.** *Fixed:* the request walkthrough (the key now exists
   before the sign-in), the glossary's "DPoP proof", and the command name
   `lab_exchange.py probe`, which this task's own files had as `run`. *Not fixed,
   filed on the backlog:* the slide deck says the helper signs for three addresses;
   it is a record of the run on 2026-12-08.
5. **A signer failure that is not a `ValueError` leaves the browser tab with a
   dropped connection.** The helper's client lets one such error out, the defect
   already on this release's roadmap as `signer-invalid-json-close`. The sign-in
   still fails and nothing is sent to Keycloak. *Accepted for this task:* that
   task's line now names the sign-in path.
6. **The task was not closed by its own plan.** True when the verifier read it;
   done with this record.

One weak spot the verifier named is left as it is: the live test for a proof made
for the wrong address checks only that Keycloak's refusal mentions DPoP, not that
it names the address. The offline test `test_token_response` checks the address
the lab's own proof names.

## Decided on the owner's behalf

- The sign-in's own key maker (`SignInKey`) repeats about ten lines of
  `ProofClient`, and the `proof` argument is optional. Both were in the approved
  plan.
- The four existing live code-binding tests now send a valid proof, so that they
  are refused for what they test and not for a missing proof.
- `Keycloak.redeem` still does not refuse a reply that carries a refresh token.
  Decision 0005 says it does; only the browser callback and `lab_exchange.py` do.
  Left for `broker-token-refresh`, which turns refresh tokens on.
- The Linux run with Python 3.12 was skipped: no code that starts processes
  changed.

## For broker-token-refresh

From the probe: a refreshed ID token has no `nonce` but the same `sid`; Keycloak
replaces the refresh token at each use when the realm sets `revokeRefreshToken`,
and reusing an old one ends the session; Keycloak enforces the session's length
itself and shortens the last tokens to fit it.
