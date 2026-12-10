# Plan: broker-token-refresh

Consumes: [spec.md](spec.md)
Status: **approved** (owner, 2026-12-10)

**Design summary.**

*The sign-in object remembers the sign-in.* The `Keycloak` class in
`components/oauth-lab/oidc.py` already redeems the sign-in code. After a successful
`redeem` it keeps three things: the person (`sub`), the sign-in (`sid`) and the
refresh token, if Keycloak sent one. It gains one method, `refresh()`: it asks the
proof maker for a proof for Keycloak's token address, posts the refresh token,
applies the same checks to the reply as `redeem`, checks the ID token with a new
keyword `renewal=True` (no `nonce` expected; `sub` and `sid` must equal the ones
kept), keeps the new refresh token in place of the old, and returns the ID token.
A reply without a new refresh token, or without `sid`, is refused. Commands that
never call `refresh()` are unchanged: the refresh token is dropped with the object.

*The authorization server gets a second table.* `ReplayStore` in
`components/oauth-as/exchange.py` has one table, `spent`. It gains `sessions`: the
digest of a `sid`, the key thumbprint of its first exchange (empty in Bearer mode)
and the time of that exchange. `reserve` takes one more optional argument, the
session to check, and does the check inside the transaction it already opens:

- no row: insert one;
- a row older than `SESSION_LIFETIME` (now 3,600): refuse, event `session_expired`;
- a row with another thumbprint: refuse, event `session_key_mismatch`.

(Changed on 2026-12-10, after the verifier's pass and by the owner's decision: the
row is keyed on the `sid` and the key thumbprint together and holds only the
time, there is no `session_key_mismatch`, and Bearer mode has no row. See the
spec's last section.)

Both refusals answer `invalid_request`, as `subject_replay` does. The one-use
record is keyed on the ID token's `jti` and the target, and kept until the token's
`exp` plus the 60 seconds and the store's 5. `Exchange.issue` requires `jti` and
`sid` (1 to 128 characters of letters, digits, `.`, `_`, `-`) and no longer
requires `nonce`. The gateway's use of the store does not pass the new argument
and is untouched. An existing database gains the table when the server starts;
its old records are harmless and expire.

*The broker gets a renewer.* Today `acquire` signs in, exchanges and closes its
connection to Keycloak. It will return a small object, `Renewal`, that keeps what
a renewal needs: the sign-in object and its connection, the assertion key, the
proof maker, and the time of the sign-in. Its one method, `renew()`, calls
`refresh()` and then `exchange_token` once or twice, and returns the new tokens.
It is ordinary blocking code, as the sign-in is, and the broker runs it on a
worker thread so the event loop keeps serving requests.

*One task keeps the session alive.* `serve_claude` in interactive mode starts a
task, `keep_alive`, in place of today's single timeout. It looks at the wall
clock about once a second, so a laptop that slept is noticed. When two minutes
remain it runs `renew()`, checks the new tokens with the same function that
checks the first ones (moved out of `run` so both use it), and then sets
`session.token`, `session.mcp_token` and `session.expiry` in one step on the
event loop. No lock is needed: a request reads the token at the moment it builds
its headers, and nothing else runs between the three assignments. The task ends
when the tokens have expired, and returns why: `hour`, `refused` or
`unreachable`. `serve_claude` waits for Claude Code, the local server or this
task, whichever is first, and prints the closing line for the reason.

*What counts as which failure.* A connection error, a timeout or a 5xx answer,
from Keycloak or the authorization server: `unreachable`, tried again after 15
seconds. A 4xx answer from either, or a reply or token that fails a check:
`refused`, not tried again. Each try is a whole renewal from the refresh step.

*The hour.* The broker notes the time when the sign-in succeeds. A renewal is not
started when the current tokens already reach to within five seconds of one hour
after it. `SESSION_LIFETIME` and the realm's `ssoSessionMaxLifespan` both become
3,600, and the existing test that ties them stays.

Alternatives that lost:

- *Renew inside a request, when a request finds the token nearly gone.* No
  background task, but a person who pauses for five minutes loses the session,
  and a request would wait on a sign-in service.
- *Make the sign-in and exchange code asynchronous.* No worker thread, but it
  rewrites accepted code that four commands share.
- *Swap the tokens under the session's lock.* The lock is held for a whole
  streamed reply, so a long answer could hold a renewal past the token's end.
- *Key the one-use record on the whole ID token's digest.* Needs no `jti`, but a
  token re-encoded with different padding of the same claims would count as new
  only if the signature still verified, which it cannot; `jti` says the same
  thing more plainly and Keycloak always sends it.

No new decision record: this carries out decision 0005, which gets a dated note
for the two differences the spec lists.

**Decided on the owner's behalf, beyond the spec.**

- A signer that fails during a renewal is treated as it is on a request: it is
  not asked again, and the session ends at once with a fourth closing line that
  says the signing helper failed.
- The audit events for a failed try are two names, not one name with a reason
  word: `session_renewal_unavailable` and `session_renewal_refused`. The broker's
  audit line has no field for a reason.
- A renewal in progress when the broker is stopped is left to finish on its
  thread; its requests time out within five seconds and its result is discarded.

**Units.** Each ends in a check and is committed before the next.

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | Authorization server. `exchange.py`: the `sessions` table and the session check in `reserve`; `issue` requires `jti` and `sid`, keys the one-use record on `jti`, passes the session; `SESSION_LIFETIME` 3,600. `realm.json`: `ssoSessionMaxLifespan` 3,600 only, so the tying test holds. Tests in `test_exchange.py`; the test for finding L-1 in `test_oauth_as_orders.py` is rewritten for the new rule; the `Replay` model and `rules.md` updated first, with a weakened configuration for each new check. | `oauth-as`, `gateway` and `broker` suites pass. New tests, per the spec's criterion. Property tests for the ID token rule (`verify-properties`). The model checker passes, and each weakened configuration breaks. Broken on purpose, one failing test each: the `jti` record; the hour check; the key check; the `sid` requirement. | **done** |
| 2 | Sign-in code. `oidc.py`: `redeem` keeps `sub`, `sid` and the refresh token; `refresh()`; `validate_id_token(..., renewal=False)`. `ExchangeLogin` passes the keyword through. Offline tests in `test_login.py` with the real class against a stand-in Keycloak. | `oauth-lab`, `oauth-as`, `gateway`, `broker` suites pass. New tests: the request carries the latest refresh token and one proof from the session key for the token address; the second call sends the second token; a refreshed ID token with another `sub`, another `sid`, a wrong audience, issuer or signature is refused; a reply with no new refresh token is refused; a sign-in ID token without `nonce` is still refused. Broken on purpose: the `sid` comparison; the `sub` comparison; the proof on the request. | **done** |
| 3 | Realm, live. `realm.json`: `use.refresh.tokens` true, `revokeRefreshToken` true, `refreshTokenMaxReuse` 0. The offline realm test and the live tests in `test_keycloak_live.py` updated and extended. | A fresh TLS folder and Keycloak container; live tests run with `LAB_TLS_DIR` set, count reported: a sign-in returns a refresh token; a refresh with the session key returns an ID token with the same `sid`; no proof and another key are refused. Broken on purpose, offline: each of the three settings. | **done** |
| 4 | Broker, renewal. `acquire` returns a `Renewal`; the token checks move out of `run` into one function; `keep_alive`; `Session` gains nothing but what the task sets. Interactive mode only. A model of renewal beside requests and expiry (`verify-tlaplus`), rules written first. Tests in a new `test_broker_renewal.py` with a clock the test controls. | `broker` suite passes. New tests: renewal at two minutes left; later requests carry the new model and MCP tokens with proofs from the same key; a request in flight completes; unreachable is retried every 15 seconds and recovers; refused is not retried; nothing starts after the hour; a slept clock ends the session. The model checker passes and its weakened configurations break. Broken on purpose: the stop at the hour; the token checks on renewed tokens; the retry limit at expiry. | **done** |
| 5 | Broker, the edges. The three closing lines and the signer line; the audit events; the "ends at the latest" line; an interactive start with no refresh token stops before Claude Code and names the fix; the single-prompt mode sends no refresh request; the refresh token reaches no log, file, environment, argument or configuration. | `broker` suite passes, with a test for each. Broken on purpose: the no-refresh-token stop; a refresh token put into the child's environment. The suite also run on Linux with Python 3.12 in Docker. | **done** |
| 6 | Documents. A renewal diagram and the corrected state diagram in `docs/concepts/interactive-session.md`; the places that say five minutes, "once per target" or "no refresh tokens" in the root `README.md`, the three component READMEs, the request walkthrough, `tokens-and-modes.md`, the glossary, the quickstart's troubleshooting table and the known limitations; a lab already running; the dated note on decision 0005; the capability map. | `uv run python tools/check_docs.py` passes; the diagrams are valid Mermaid. | **done** |
| 7 | Whole checks. | All seven suites, `uv run ruff check`, the docs check, `bash deploy/aws/rehearse.sh` (the host imports the same realm), both verification skills' full runs, and the three offline checks with the installed Claude Code. Skipped tests reported as skipped. | **done** |
| 8 | Live lab run on this Mac, from a fresh clone under the home folder. The owner signs in twice. | An interactive session with the Secure Enclave key in MCP mode lasting at least eleven minutes, a prompt answered after each of two renewals; a second session in which the synthetic person is disabled at Keycloak and the session ends within five minutes with the "refused" line. Recorded in `live-run.md`. | **done** |
| 9 | Verifier pass and close. Findings answered in `outcome.md` with the list of checks broken on purpose; lessons captured; roadmap row set to shipped; pull request opened. | The pull request's checks, every line read. The merge waits for the owner's word. | **done** |

**Risks.**

- *The real address.* The probes used plain HTTP on another port. Unit 3 is the
  first use of the lab's HTTPS address with a refresh, before the broker depends
  on it.
- *The worker thread and the software proof maker.* Its table of server nonces is
  touched from the thread and the event loop, for different addresses. Unit 4
  reads `ProofClient` before relying on that, and the model covers the order of
  the swap, not the table.
- *Existing tests that replace `asyncio.timeout`.* The interactive tests fake the
  single timeout this plan removes; they are rewritten against the controlled
  clock in unit 4, not deleted.
- *The Secure Enclave helper is asked from a second thread.* Its client already
  takes a lock per request. One slow proof still stalls others; that stays with
  `hardware-proof-nonblocking`.

**Rollback.** Each unit is one commit on the task branch. Units 1 to 3 change
what the servers accept; reverting the branch and recreating Keycloak restores
the five-minute session. Nothing is stored that outlives a lab folder.
