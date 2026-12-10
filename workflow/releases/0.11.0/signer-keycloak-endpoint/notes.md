# Notes: signer-keycloak-endpoint

**Next action.** The spec is a draft waiting for the owner's approval. After that:
write `plan.md` and stop again, because the plan needs approval too (key-handling
and token-handling code).

**Done so far.**

- 2026-12-09: the owner confirmed 0.11.0 as the roadmap listed it; the roadmap now
  shows it as the current release.
- 2026-12-09: probe against Keycloak 26.7.5, written up in
  [probe/README.md](probe/README.md). It also answers three questions that belong
  to `broker-token-refresh`: a refreshed ID token has no `nonce`; Keycloak replaces
  the refresh token at each use when the realm says so, and reuse ends the
  session; Keycloak enforces the session's length itself.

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
