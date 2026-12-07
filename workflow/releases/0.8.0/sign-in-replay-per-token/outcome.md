# Outcome: sign-in-replay-per-token

Release: 0.8.0 · Roadmap line: `sign-in-replay-per-token` · A bug fix · Written 2026-12-07

Plan: [plan.md](plan.md), approved by the owner on 2026-12-07.

## The bug

Finding L-1 of [`verify-tlaplus`](../verify-tlaplus/outcome.md). The
authorization server accepts a sign-in once per target and remembers it by the
nonce in its ID token. It kept that record for about 65 seconds, as long as one
ID token can be offered. A second ID token from the same sign-in, with the same
nonce and a later issue time, was accepted after that: 200, 400, then 200.

## The fix

- `components/oauth-as/exchange.py`: the record is kept until 10 hours and 60
  seconds after the offered token was issued (`SESSION_LIFETIME`). The store
  adds its usual 5 seconds.
- `components/oauth-lab/realm.json`: the realm states the 10 hours,
  `ssoSessionMaxLifespan`, which is Keycloak's default.

Nothing else changed: which tokens are accepted, the record's key, the records
for client assertions and DPoP proofs, and the replay store.

## What it does not cover

An identity provider whose sessions last longer than 10 hours and that issues a
later ID token for the same sign-in. In Keycloak, "remember me" and offline
sessions can extend a session; both are off in the lab. Listed in the root
`README.md` under Known limitations and in the authorization server's README.

It was never shown that Keycloak issues a second ID token with one nonce. In
the lab it cannot: no refresh token, and a sign-in code works once. The tests
sign a second token themselves, as the fixtures do.

## How it was shown

- The test that was marked as expected to fail is an ordinary test, for the
  model target and the MCP target, on a frozen clock: 200; refused at once;
  refused 66 seconds later, where it used to be accepted; refused 10 hours and
  65 seconds later; accepted one second after that, which is one second later
  than any token of a 10-hour session can be offered.
- A test checks that the realm file and the constant agree.
- Three mutants in the model checking list each fail the test: the old record
  lifetime (`O-REPLAY-1a`), a record one second short (`O-REPLAY-1b`), and the
  long record for the model target only (`O-REPLAY-1c`). 3 caught.
- The replay model is of the store, which did not change. Its configuration
  for this finding is now `Replay.weak-expiry-varies.cfg`, a "must break"
  check. `check.py Replay`: 15 checks, 15 as expected. Rule T-REPLAY-1 says how
  a sign-in now meets the rule and under which condition.
- The diagram and text in
  [the authorization server walkthrough](../../../../docs/concepts/authorization-server-walkthrough.md)
  say how long each record is kept.

## The independent verifier

Verdict: "holds with caveats". On a frozen clock against the real token
endpoint it found the exact boundary: refused through 10 hours and 65 seconds,
accepted at 66, for both targets. That is outside the assumption in every case
it tried: when the first token offered is not the first issued, when
Keycloak's clock is 5 seconds ahead, and when the server's clock steps back 5
seconds after a purge (a margin of one second). Nothing accepted before is
refused now; a refused call still writes nothing; old rows are still purged.

| Finding | Answer |
| --- | --- |
| The MCP target's record lifetime was not tested: a mutant that kept the short record for that target survived | Fixed: the test runs for both targets, and the mutant is `O-REPLAY-1c` |
| The 60 seconds were pinned loosely: 45 in their place survived | Fixed: the test asserts the exact second on both sides, and `O-REPLAY-1b` is now one second short |
| The authorization server's README did not mention the 10-hour record, and rule T-REPLAY-1 left out the condition | Fixed in both |
| Not confirmed offline: that `ssoSessionMaxLifespan` is the right key and 36000 the default for Keycloak 26.7.5; and "remember me", offline sessions or an added mapper could let a session outlast it. None is on in the lab | The live run showed Keycloak 26.7.5 imports the realm file with the key and signs users in. The other settings are named in the README |
| The nonce is chosen by the client, so a client that reused one in a new session more than 10 hours later would be accepted | True and unchanged. The broker makes a random nonce for each sign-in |
| A sign-in made just before an upgrade to this code is protected for 65 seconds only | Accepted: the lab is rebuilt for each run |

## Checks run

Offline, on this Mac (Python 3.14.7), 2026-12-07: `oauth-as` 251 passed;
gateway 362 passed; broker 156 passed and 15 skipped (hardware signer); tools
185 passed; lint and the documentation check pass. The verifier also ran
`oauth-lab`: 34 passed, 13 skipped (the live Keycloak tests).

Offline, on Linux in a `python:3.12-slim` container (Python 3.12.16), from an
export of the first commit under the home folder: `oauth-as` 251 passed;
gateway 361 passed and 1 skipped; broker 156 passed and 15 skipped. The second
commit changed one test and documentation.

## The live lab run

Done on 2026-12-07 on this Mac, from a fresh clone of the branch at commit
`020e768` under the home folder, with the quickstart's blocks pasted as
documented and the owner signing in to Keycloak as `synthetic-employee`.

- Keycloak 26.7.5 started from the changed realm file; the file it imported
  holds `ssoSessionMaxLifespan: 36000`.
- The documented flow: the broker ended with `invocation_succeeded` and
  `MOCK_OK — Local inference working`, exit code 0. The authorization server
  logged one nonce challenge and one `exchange_succeeded`; the gateway one
  nonce challenge and one `invocation_succeeded`.
- The same sign-in offered twice: the authorization server was restarted with
  `--allow-bearer`, as its README documents, and `lab_exchange.py probe` ran
  after a second sign-in. It printed `component_03_succeeded`. The server
  logged one `exchange_succeeded`, one `subject_replay` for the ID token
  offered again, and two `subject_rejected` for the two tokens of the wrong
  kind.
- No traceback in any log.

Not shown live: a second ID token for one sign-in, because this Keycloak does
not issue one. The 10-hour boundary rests on the frozen-clock test.

The lab's keys and certificates, the Keycloak container and the clone were
removed afterwards.
