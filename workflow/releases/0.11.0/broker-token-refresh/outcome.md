# Outcome: broker-token-refresh

Status: built and verified; waiting for the owner's word to merge the pull request.

## What was built

An interactive broker session (`--interactive`) used to end when its five-minute
tokens expired. The broker now gets the next tokens two minutes before the end,
for up to one hour after the sign-in, without the person signing in again.

- `components/oauth-lab/realm.json`: Keycloak issues a refresh token that works
  once and only with the sign-in's DPoP key; a sign-in lasts one hour.
- `components/oauth-lab/oidc.py`: `Keycloak.refresh` trades the refresh token for
  the next ID token of the same sign-in, with a proof from the session key. It
  tells "could not be reached" and "the signer failed" from a refusal.
- `components/oauth-as/exchange.py`: each ID token is accepted once per target,
  by its own `jti` (before: by the sign-in's `nonce`, which a refreshed ID token
  does not carry). A new record counts one hour for each sign-in (`sid`) and
  key, from their first exchange; no token is issued that lasts past it.
- `components/broker/broker.py`: `acquire` keeps what renewal needs (`Renewal`),
  in memory only; `keep_alive` renews, retries every 15 seconds when a service
  gives no answer, stops at a refusal, and ends the session with a line that
  says why. A fixed prompt is unchanged and keeps no refresh token.
- Models and rules: `Sessions.tla` (the sign-in record) and `Renewal.tla`
  (`keep_alive`), with rules T-SESSION-1 to 3 and T-RENEW-1 to 5, and property
  rule P-REPLAY-4.
- Documents: "How a session is kept alive" and the corrected state diagram in
  `docs/concepts/interactive-session.md`, the authorization server walkthrough,
  four READMEs, the glossary, the quickstart, known limitations, a dated note on
  decision 0005, and the capability map.

## How it was verified

- Probes of Keycloak 26.7.5 before the spec and after the verifier's pass:
  [probe/README.md](probe/README.md).
- Live lab run with the owner, 2026-12-10: [live-run.md](live-run.md). A
  17-minute session with the Secure Enclave key, four renewals, prompts with tool
  calls answered after two of them, a second broker from the same browser, and
  both ended by a sign-out at Keycloak.
- Offline, at the pull request's commit: mock-llm 27 passed; mock-mcp 28 passed;
  oauth-lab 86 passed, 23 skipped (the live Keycloak tests; all 23 passed with
  `LAB_TLS_DIR` set in unit 3, before the last three offline tests were added);
  oauth-as 257 passed; gateway 582 passed; broker 229 passed, 20 skipped (the
  hardware signer tests, not run by this task; the live run used the real
  helper); tools 185 passed. The linter and the docs check pass.
- On Linux with Python 3.12 in Docker, after the last code change: oauth-lab 86
  passed, 23 skipped; oauth-as 257 passed; broker 229 passed, 20 skipped.
- Model checker: `Sessions` 8 and `Renewal` 14 configurations, all as expected;
  the whole set was 74 of 74 before one `Sessions` configuration was removed.
- Deliberate mistakes: properties 215 of 215 caught, orders 47 of 47 caught,
  both lists run whole after the last code change.
- `bash deploy/aws/rehearse.sh` (REHEARSAL PASSED) and the three offline checks
  with Claude Code 2.1.337 (`manual_claude_check.py` with no option, `--mcp`,
  `--bedrock-mcp`), run again after the last code change: all passed.

## Decided on your behalf

- A sign-in's first use is remembered for a day, not an hour, so the server's
  hour holds only while the identity provider's sessions last under a day.
- Five closing lines, not the spec's three, and three log events for a failed
  renewal: the signer and the "slept" case each got their own.
- Renewed tokens that arrive after the old ones expired are dropped.
- When Keycloak's reply to a refresh could not be checked because its keys could
  not be fetched, the new refresh token is kept.
- The verifier pass was run before the live run, and the live run's "disabled
  person" became a sign-out at Keycloak (the lab has no administrator account).
- Verifier finding 4's third item is accepted, not fixed.

The one decision that was yours, and that you took on 2026-12-10: the record is
per sign-in and key (the spec's last section).

## Not verified

- The Mermaid diagrams: the owner saw all three of the page rendered on
  2026-12-10 and asked for clearer labels (the new tokens; how Claude Code is
  stopped). The labels changed after that have not been seen rendered again.
- The one-hour end, the "could not be reached" and "signer failed" endings and a
  sleep, live. Offline tests and the model cover them.
- The 20 hardware signer tests were not run by this task.

## Decided or found while building

- *Unit 1.* A sign-in's row is kept for a day (`SESSION_KEPT`), not for the hour.
  The model showed why (`Sessions.weak-row-removed-early.cfg`): if the row is
  removed when the hour ends and Keycloak still issues ID tokens for the sign-in,
  the next exchange starts a new hour. The server's one-hour limit therefore holds
  only while Keycloak's sessions last less than a day. The spec says "it holds
  even when Keycloak's realm says otherwise"; that is true up to a day. To say in
  the documents and the outcome.
- *Unit 1.* The last token of a sign-in is cut to end with the hour
  (`first + SESSION_LIFETIME`), so no token outlasts it. Not in the plan's text;
  it follows from the spec's "one sign-in lasts at most one hour".
- *Unit 1.* The hour is counted from the first exchange at the authorization
  server, a few seconds after the sign-in at Keycloak, because no ID token says
  when the person signed in.
- *Unit 1.* Two deliberate mistakes in code this task does not touch
  (`M-TPARTS-1c`, `M-TOOLS-2s`) stopped being caught when constants were added to
  `exchange.py`. The property-test library draws examples from constants in the
  project's code. An example is now pinned in each test, and the lesson is in
  `workflow/PROJECT.md`.
- *Unit 2.* The sign-in code tells three failures apart with two new kinds of its
  own error: `LoginUnavailable` (no connection, a timeout, a 5xx answer) and
  `SignerFailed`; everything else is the plain `LoginError`, which the broker will
  treat as a refusal. A refreshed ID token that carries a `nonce` is not refused
  for it; the spec says none is expected, not that one is forbidden.
- *Unit 3, live, 2026-12-10.* A fresh Keycloak 26.7.5 from this branch's realm, on
  the lab's real address (HTTPS, port 8080), with a throwaway TLS folder outside
  `~/secure-claude-lab`; both removed afterwards. With `LAB_TLS_DIR` set the
  `oauth-lab` suite ran 106 tests and all passed: 83 offline and 23 live (17
  before this task, 6 new). The new ones show a refresh through the real sign-in
  class, twice, with three different ID token `jti` values and one `sid`; a
  refresh refused with no proof, another key, a proof for another address and a
  malformed proof, none of which used the refresh token up; and a used refresh
  token refused, after which the newer one is refused too. This settles the
  plan's first risk: the real address works.
- *Unit 4.* `acquire` returns four things, the fourth being the `Renewal` or
  `None`, not a `Renewal` alone as the plan's sentence reads: its three existing
  results are still needed.
- *Unit 4.* Four things the plan did not spell out, each from writing the rules
  first. Tokens that arrive after the old ones have expired are dropped, so a
  session that ended is not revived (the computer slept while the answer was on
  its way). A try that outlasts the tokens is given up at their end. Renewed
  tokens that expire no later than the old ones are the last try, and the reason
  is "the hour is up": this is what happens when Keycloak's hour ends a few
  seconds before the broker's. And the broker cuts any expiry to its own hour.
- *Unit 4.* The closing line for a refusal does not name Keycloak, because the
  refusal can also come from the authorization server: "it could not be renewed,
  because the request was refused."
- *Unit 4.* Renewed tokens must be for the same targets as the first ones: a
  renewal that leaves the MCP token out in MCP mode is a refusal.
- *Unit 4.* The sign-in object keeps Keycloak's access token and the ID token
  only until they are used; both are dropped after the sign-in and after each
  renewal. Only the refresh token stays.
- *Unit 4.* The plan's risk about the software proof maker's table of server
  nonces: read. The renewal thread writes the entry for the authorization
  server's address and the event loop the entries for the two gateways; each is
  one dictionary assignment. Left as it is.

## Checks broken on purpose

| Unit | What was broken | What failed |
|---|---|---|
| 1 | The one-use record keyed on `sid` instead of `jti` (O-REPLAY-1a) | `test_an_id_token_is_accepted_once_and_the_next_one_of_the_sign_in_is_accepted` |
| 1 | The one-use record gone while the token can be offered (O-REPLAY-1b) | the same |
| 1 | No one-use record for the MCP target (O-REPLAY-1c) | the same, MCP case |
| 1 | The hour check removed (O-SESSION-1a); a row kept only an hour (O-SESSION-1b); the last token not cut to the hour (O-SESSION-1c) | `test_a_sign_in_is_honoured_for_one_hour_from_its_first_exchange` |
| 1, changed after the verifier's pass | The record for the sign-in alone, whatever the key (O-SESSION-2a); a record for a token without a key (O-SESSION-2b). The first version of 2a removed a key check that no longer exists | `test_each_key_of_a_sign_in_has_an_hour_of_its_own`; `test_a_sign_in_is_honoured_for_one_hour_from_its_first_exchange` |
| 1 | The row written before the token is made (O-SESSION-3a) | `test_a_first_exchange_that_fails_to_mint_leaves_no_row` |
| 1 | Five changes to the session check (M-REPLAY-4a to 4e) | `test_p_replay_4_sign_in_rows_agree_with_the_plain_model` |
| 1 | The `sid` requirement removed; the `jti` requirement removed | `test_subject_claims_and_dependencies`, each |
| 2 | The `sid` comparison; the `sub` comparison; both together | `test_a_refresh_reply_that_fails_a_check_is_refused_and_nothing_is_kept` |
| 2 | The proof left off the token requests | `test_a_refresh_sends_the_latest_refresh_token_with_a_proof_from_the_session_key`, `test_token_response` |
| 2 | Always the first refresh token sent | `test_a_refresh_sends_the_latest_refresh_token_with_a_proof_from_the_session_key` |
| 2 | A reply without a new refresh token accepted | `test_a_refresh_reply_that_fails_a_check_is_refused_and_nothing_is_kept` |
| 2 | The sign-in no longer needs a nonce; the nonce not compared | `test_a_refreshed_id_token_is_not_accepted_as_a_sign_in`; `test_invalid_identity` |
| 3 | Each of four realm settings, offline: refresh tokens off; not replaced at each use; one reuse allowed; a ten-hour session | `test_the_realm_makes_keycloak_require_a_proof_and_issue_one_use_refresh_tokens_for_an_hour`, each |
| 4 | Nineteen changes to the renewal code (O-RENEW-1a to 6k in `workflow/verification/tlaplus/mutants.toml`): revived after expiry; no cut to the hour; a refusal tried again; no stop at the hour; a failed signer asked again; no end when nothing later is to be had; a wait never given up; a stale reason; tried every second; one minute left; only the model token replaced; renewed tokens not checked; a target left out; the event loop blocked; a signer failure not named (two ways); used tokens kept; an unwrapped connection error; a 4xx tried again | a test in `test_broker_renewal.py` for each; the list names it |
| 5 | Six changes (O-RENEW-7a to 7f): an interactive start without a refresh token; the refresh token put into Claude Code's environment; a renewed token written to the log; a fixed-prompt session that keeps its connection to Keycloak; every ending reported as an expired token; the start naming the first tokens' end | a test in `test_broker_renewal.py` for each. The log one was not caught at first: the leak test looked only for Keycloak's tokens, and now looks for the renewed gateway tokens too |

Model checker, 2026-12-10, before the record became per key (8 configurations since): `Sessions`, 9 configurations, all as expected (the
main one holds at 2 processes, 2 keys, 12 clock steps; 5 weakened ones break; 3
situations are reached). A pass says no order of events breaks the rules in the
model at those sizes, not that the model matches the code.

`Renewal`, 14 configurations, all as expected: the main one and two others hold
(services that cut the tokens at the hour, a little before it, or not at all), 6
weakened ones break, 5 situations are reached. Sizes: tokens of 3 clock steps, an
hour of 8, a clock of 10. The model does not show that a wait ends; the test
`test_a_renewal_that_outlasts_the_tokens_is_given_up` does, on the real code.

Linux, Python 3.12 in Docker, 2026-12-10, after unit 5: the broker suite, 228
passed, 20 skipped (the hardware signer tests).

Unit 6: the docs check passes. Not verified: that the two new Mermaid diagrams in
`docs/concepts/interactive-session.md` render. Rendering them with the Mermaid
command-line tool in Docker was refused by the permission rules; look at the page
on GitHub once the branch is pushed.

Unit 7, whole checks, 2026-12-10, all offline, at commit "docs: explain how an
interactive session is renewed and how it ends":

- Suites: mock-llm 27 passed; mock-mcp 28 passed; oauth-lab 83 passed, 23 skipped
  (the live Keycloak tests, without `LAB_TLS_DIR`; they passed live in unit 3);
  oauth-as 257 passed; gateway 582 passed; broker 228 passed, 20 skipped (the
  hardware signer tests, without `SECURE_SIGNER_TEST_BINARY`); tools 185 passed.
- `uv run ruff check` and `uv run python tools/check_docs.py`: pass.
- `bash deploy/aws/rehearse.sh`: REHEARSAL PASSED. `shellcheck deploy/aws/*.sh`: clean.
- Model checker, every model: 74 checks, 74 as expected.
- Deliberate mistakes, both lists whole: properties 215 of 215 caught; orders 42
  of 42 caught.
- `manual_claude_check.py` with no option, `--mcp` and `--bedrock-mcp`, with
  Claude Code 2.1.337: all three passed.

## Verifier pass, 2026-12-10

Brought forward, before the live run. Six findings.

1. **A second sign-in from the same browser is refused. Confirmed, fixed.** The
   record ties a `sid` to one key and one hour; each broker run makes a new key;
   Keycloak gives every sign-in from one browser the same `sid`
   ([probe, second part](probe/README.md#second-part-after-the-verifiers-pass)).
   So the second DPoP command within an hour fails with `session_key_mismatch`,
   the fixed prompt included. Asking Keycloak to re-authenticate does not change
   the `sid`. The owner chose, the same day: the record is per `sid` and key, so
   each key has its own hour, and there is none without a key. Rules restated
   first, then the model (`PerKey` in place of `KeyCheck`; 8 configurations, all
   as expected; the no-lock configuration was removed because no rule of this
   model depends on the lock any more), the code, the tests
   (`test_each_key_of_a_sign_in_has_an_hour_of_its_own`) and two deliberate
   mistakes (O-SESSION-2a, 2b). All 47 order mistakes and the five of P-REPLAY-4
   are caught.
2. **The leak test was flaky** (2 failures in 18 runs): tokens of one second could
   end before the stand-in Claude Code had started. Fixed: three seconds, and the
   closing-line tests likewise.
3. **A refresh whose reply could not be checked lost the new refresh token.** When
   Keycloak's keys could not be fetched after a good reply, the broker tried again
   with the token Keycloak had already replaced, which Keycloak answers by ending
   the sign-in. Fixed in `Keycloak.refresh`: the new refresh token is kept when
   the check could not be made (not when it failed). O-RENEW-8c.
4. **Three checks no test noticed.** An ID token written to the log: the test
   looked for a marker a real ID token does not contain; it now looks for the ID
   tokens themselves (O-RENEW-8d). The first ID token kept after its exchange: now
   tested (O-RENEW-8b). The third, `alive_task in done` alone in `serve_claude`,
   is left: it differs only when Claude Code exits in the same instant as the
   tokens end, and then either exit is right. Accepted.
5. **The form of Keycloak's `jti` and `sid`.** Checked in the probe's second part:
   both fit the pattern.
6. **A signer that failed on a request ended with "its token has expired".**
   Fixed: `keep_alive` gives the signer as the reason (O-RENEW-8a).

Also from the verifier: the gateway suite is 581 passed, 1 skipped on the Python
that `uv` installs (the known build difference), 582 on this Mac's own.

