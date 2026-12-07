# Plan: sign-in-replay-per-token

Release: 0.8.0 · Roadmap line: `sign-in-replay-per-token` · A bug fix · Written 2026-12-07

Plan approval is required: this changes replay protection.

## The bug

Finding L-1 of [`verify-tlaplus`](../verify-tlaplus/outcome.md). The
authorization server accepts a sign-in once per target. It remembers the
sign-in by its nonce, and keeps that record until about 65 seconds after the
ID token was issued, because that token cannot be offered after that.

A second ID token from the same sign-in carries the same nonce and a later
issue time. Offered after the record is gone, it is accepted: the statuses are
200, 400, then 200. The owner decided on 2026-12-06 that one sign-in gives one
exchange per target, however many ID tokens carry its nonce.

It has not been shown that Keycloak issues a second ID token with the same
nonce. In the lab it cannot: the client gets no refresh token and a sign-in
code works once. The fix is a second line of defence for a setting that
differs.

## The change

Keep the record for as long as the sign-in's session at Keycloak can last, not
for as long as one token can.

- `components/oauth-as/exchange.py`: the record of a sign-in is kept until
  10 hours and 60 seconds after the offered token was issued. Ten hours is the
  longest a Keycloak session lasts; 60 seconds is how old a token may be when
  offered. No token of the same sign-in can be issued after the session ends,
  so none can be offered after the record is gone.
- `components/oauth-lab/realm.json`: state the 10 hours
  (`ssoSessionMaxLifespan`). It is Keycloak's default today; written down, a
  test can check that the realm and the authorization server agree.
- Nothing else changes: which tokens are accepted, the records for client
  assertions and DPoP proofs, the store itself, and the record's key.

The cost is one small row per sign-in kept for 10 hours instead of one minute.

## What it does not cover

An identity provider whose sessions last longer than the realm says. The test
on the realm file guards the lab's own setting; a reader who changes the realm
must change the constant. This goes in the root `README.md` under Known
limitations.

## The choice not taken

Never deleting a sign-in's record. The rule would then hold with no condition,
and the replay database would grow by a row per sign-in for ever. A reference
implementation should show a record that lives as long as the thing it guards
and no longer.

## How it will be shown

- The test marked as expected to fail becomes an ordinary test: 200, 400, and
  400 again 66 seconds later. A second test offers a sibling token just before
  the 10 hours are over and is refused.
- A test that `realm.json` and the constant agree.
- A mutant that restores the old record lifetime must fail a test.
- The replay model is of the store, which this task does not change. Its
  configuration for this finding stays as a "must break" check under a name
  that says what it weakens; rule T-REPLAY-1 says that a sign-in now meets the
  rule within one session.
- The diagram for the exchange under `docs/concepts/` says how long a sign-in
  is remembered.
- The `oauth-as`, `gateway` and `broker` suites, on this Mac and on Linux with
  Python 3.12; lint and the documentation check.
- An independent verifier pass, answered in the task's record.
- A live lab run with the owner signing in, because replay protection and the
  realm file change: the documented flow, then the same sign-in token offered a
  second time and refused.
