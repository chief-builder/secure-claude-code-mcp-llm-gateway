# Spec: broker-token-refresh

Consumes: [intent.md](intent.md) · Evidence: [probe/README.md](probe/README.md) and
the [probe of `signer-keycloak-endpoint`](../signer-keycloak-endpoint/probe/README.md)
Status: **approved** (owner, 2026-12-10)

**Behavior.**

*Keycloak issues a refresh token.* The lab's realm switches refresh tokens on for
its client, replaces the refresh token at each use (`revokeRefreshToken`, with
`refreshTokenMaxReuse` at 0), and ends a session one hour after the sign-in
(`ssoSessionMaxLifespan` goes from 36,000 seconds to 3,600). The sign-in already
carries a proof from the session's key, so the refresh token is bound to that key.

*The broker keeps it in memory.* In an interactive session the broker keeps the
refresh token for the life of the session: never in a file, a log line, an
environment variable or anything Claude Code can read. The single-prompt mode and
every other command that signs in discard it, as they discard Keycloak's access
token, and do not renew.

*The broker renews before a token runs out.* When the current tokens have two
minutes left, the broker:

1. sends the refresh token to Keycloak's token address with a proof from the
   session's key, and receives a fresh ID token and the next refresh token;
2. checks that ID token as it checks the sign-in's, except that it expects no
   `nonce` and instead requires the same person (`sub`) and the same sign-in
   (`sid`) as the first;
3. exchanges it at the authorization server for a model token, and in MCP mode
   for an MCP token, exactly as at the start, and checks the results the same way;
4. puts the new tokens in place of the old ones together. A request already on
   its way finishes with the token it started with.

Claude Code notices nothing. The proofs come from the same key as before, software
or Secure Enclave.

*A renewal that fails is tried again.* If Keycloak or the authorization server
cannot be reached, or answers with a server error, the broker tries the whole
renewal again every 15 seconds while the current tokens are valid. If Keycloak
refuses the refresh token (`invalid_grant`: the person was disabled, the session
was ended, or the hour is up), or the authorization server refuses the ID token,
it does not try again. Either way the current tokens stay in use until they
expire, and then the session ends as it does today.

*One sign-in lasts at most one hour.* The broker stops renewing when the hour is
up; the last tokens are shortened to end with it, as the probe showed Keycloak
does. At the start the broker prints when the session will end at the latest.

*The session's end says why.* The closing line is one of three: the sign-in
reached one hour; Keycloak refused to renew it; or it could not be renewed
because a service could not be reached. Each says to start the broker again. The
audit log gains `session_renewed` for each renewal, `session_renewal_failed` for
each failed try with a fixed word for the reason, and the existing `session_ended`
keeps its place. No token, address or reply text is logged.

*A laptop that sleeps past the token's end has ended its session*, as decision
0005 says. Nothing tries to revive it.

*The authorization server accepts each ID token once.* Today its one-use record is
keyed on the sign-in's `nonce`, which a refreshed ID token does not carry. The new
rule:

- Every ID token must carry a `jti` and a `sid`. The `nonce` is no longer
  required: the broker still checks it at sign-in, where it means something.
- An ID token is accepted once for each target. The record is keyed on its `jti`
  and the target, and is kept until the token can no longer be offered.
- The first exchange of a sign-in records its `sid`, the time, and in DPoP mode
  the thumbprint of the key that signed the proof. A later exchange of the same
  `sid` is refused if more than one hour has passed since the first, or if its
  proof comes from another key. This is the authorization server's own one-hour
  limit: it holds even when Keycloak's realm says otherwise, as in a lab left
  running with the old realm. An ID token does not say when the person signed in
  (the probe looked), so the server remembers it.
- All other checks of the ID token stay: signature, issuer, audience, type,
  policy, a life of at most 300 seconds, and use within 60 seconds of issue.

*A lab left running with the old realm.* Keycloak reads the realm file only when
its container is first made. With the old realm it issues no refresh token. An
interactive broker then stops before it starts Claude Code, with a line that says
Keycloak issued no refresh token and to remove and recreate Keycloak. This also
answers the question the roadmap left to this task: the broker does not read
inside the refresh token to see whether it names a key. It always sends a proof at
sign-in, already requires Keycloak's reply to say `DPoP`, and a Keycloak that
would not require a proof is one that issues no refresh token.

**Scope.** `components/oauth-lab` (the realm file, a refresh request and the check
of a refreshed ID token), `components/oauth-as` (the one-use rule and the sign-in
record), `components/broker` (keeping the refresh token, the renewal, the closing
lines and audit events), their tests and live tests, the documents that say a
session lasts five minutes or that refresh tokens are off, a diagram under
`docs/concepts/`, the capability map, and a note on decision 0005 for the two
places where it differs from what was found (below).

**Non-goals.**

- Renewal in the single-prompt mode or in `lab_invoke.py`. Neither outlasts a
  token.
- Bearer mode. The broker has none; `lab_invoke.py` in Bearer mode is unchanged
  apart from the authorization server's new rule, which applies in both modes.
- Signing in again in the browser when a renewal fails or the hour is up.
  Decision 0005 left it out.
- Making a hardware proof non-blocking. The renewal asks for three to five more
  proofs every three minutes; it runs off the event loop so it does not stall
  requests itself, but one slow proof still stalls the others. That is
  `hardware-proof-nonblocking`, next in this release.
- A reply Keycloak sent and the broker never received. Keycloak has then replaced
  the refresh token, the broker's next try offers the old one, and Keycloak ends
  the whole session. The session then ends at the current token's expiry with the
  "refused" line. Accepted risk: it needs a connection lost in one exact moment on
  loopback or an SSH tunnel, and it fails closed.
- Telling Keycloak to end its session when the broker exits. The refresh token is
  gone with the broker's memory and does not work without the key.
- Making the one-hour limit configuration.

**Other requirements.**

- Token validation, replay protection and the broker's local side change: the
  plan needs the owner's approval before any code is written.
- Each changed or added check is shown to be tested by breaking it on purpose.
- Renewal runs beside requests, so the orders of events are checked with the
  project's TLA+ model skill, and the new ID token rules with property tests.
- Process and timing code is run on Linux with Python 3.12 before the push.
- A change under `deploy/aws` or to the realm the host uses is followed by the
  host rehearsal.
- An independent verifier pass before the pull request.

**Acceptance criteria.**

- [ ] Offline: with a clock the test controls, an interactive session's tokens
      are renewed when two minutes remain; a request after the renewal carries
      the new model token, and in MCP mode the new MCP token, with a proof from
      the same key; a request in flight during the renewal completes.
- [ ] Offline, with the real sign-in class against a stand-in Keycloak: the
      refresh request carries the latest refresh token and one proof from the
      session key for Keycloak's token address; the second renewal sends the
      second refresh token.
- [ ] Offline: a refreshed ID token is refused by the broker if its `sub` or
      `sid` differs from the sign-in's, if it carries the wrong audience or
      issuer, or if its signature does not verify.
- [ ] Offline: an unreachable Keycloak or authorization server is tried again
      every 15 seconds and the session continues when a try succeeds; an
      `invalid_grant` is not tried again; in both cases requests are served until
      the current token expires and the right closing line and audit events
      follow.
- [ ] Offline: no renewal starts after one hour from the sign-in, and the closing
      line says the hour is up.
- [ ] Offline: the refresh token appears in no log line, no file, and not in
      Claude Code's environment, arguments or configuration; the single-prompt
      mode sends no refresh request.
- [ ] Offline: an interactive broker that receives no refresh token stops before
      it starts Claude Code and names the fix.
- [ ] Offline, at the authorization server: the same ID token is accepted once
      per target and refused the second time; two ID tokens of one `sid` are both
      accepted; one without `jti` or `sid` is refused; an ID token of a `sid`
      first seen more than an hour ago is refused; one whose proof comes from a
      different key than the `sid`'s first exchange is refused; a sign-in's ID
      token with a `nonce` is still accepted.
- [ ] Live Keycloak tests (with `LAB_TLS_DIR` set): a sign-in returns a refresh
      token; a refresh with a proof from the session key returns an ID token with
      the same `sid`; a refresh with no proof, and one with another key, are
      refused.
- [ ] Broken on purpose, each with at least one failing test, then restored: the
      `sid` and `sub` comparison of a refreshed ID token; the proof on the refresh
      request; the `jti` one-use record; the one-hour check and the key check of
      the sign-in record; the stop at one hour in the broker; the realm's three
      settings; the check that no refresh token reaches Claude Code.
- [ ] A live lab run on this Mac, from a fresh clone, recorded in the task
      folder: an interactive session with the Secure Enclave key in MCP mode that
      lasts at least eleven minutes with a prompt answered after each of two
      renewals; and one in which the synthetic person is disabled at Keycloak and
      the session ends within five minutes with the "refused" line.
- [ ] `docs/concepts/` has a diagram of a renewal; the READMEs, the request
      walkthrough, the glossary and the known limitations describe the new
      behavior and what to do with a lab already running.
- [ ] All seven test suites, the linter, the docs check and the three offline
      checks with the installed Claude Code pass; the capability map line reads
      done; the roadmap row reads shipped.

**Where this differs from decision 0005.** Two points, to be added to the decision
as a dated note, not rewritten:

- It says `login.py` refuses a reply from Keycloak that contains a refresh token.
  It does not: only the browser's redirect and `lab_exchange.py` refuse one;
  `Keycloak.redeem` ignores it.
- It expected the authorization server's new record to be keyed on something the
  sign-in carries. It is keyed on each ID token's `jti`, with the `sid` kept
  beside it.

**Open questions.** Four choices for the owner, each with the recommendation taken
above:

1. *Should the authorization server hold its own one-hour limit and tie a sign-in
   to one key?* Taken: yes, both, in one small record keyed on `sid`. Without it
   the hour rests on a Keycloak setting alone, which a lab left running does not
   have, and nothing stops the ID tokens of one sign-in being exchanged under
   different keys. The cost is a second table in the replay database and two more
   checks to test. The smaller version is the `jti` rule alone.
2. *What should an interactive broker do when Keycloak issues no refresh token?*
   Taken: stop and name the fix. The other choice is to run for five minutes as
   before with a warning, which is friendlier and leaves a person wondering why
   the session ended.
3. *Should the broker read inside the refresh token to check that it names its
   key?* Taken: no. A client is not meant to read one, and the case it would catch
   cannot arise here.
4. *Does the live run wait a full hour to watch the end?* Taken: no. Eleven
   minutes shows two renewals; the hour's end is shown offline with a controlled
   clock, and the earlier probe watched Keycloak end a 75-second session. A
   one-hour run can be added to the release's closing run on AWS if wanted.

## Changed during the build

**2026-12-10, the sign-in's record is per key (owner's decision).** The spec
above says a later exchange of the same `sid` "is refused ... if its proof comes
from another key". That was built and then withdrawn. The verifier's pass and a
[second probe](probe/README.md#second-part-after-the-verifiers-pass) showed that
Keycloak gives every sign-in from one browser the same `sid`, also when asked to
make the person sign in again, while each broker makes its own key. So the second
broker run within the hour was refused, the fixed prompt included.

What holds now: the authorization server counts one hour for each sign-in and
key, from their first exchange, and counts none for a token without a key. The
acceptance line "one whose proof comes from a different key than the `sid`'s
first exchange is refused" no longer applies; in its place, a second key is
accepted and has an hour of its own. Open decision 1 is therefore answered "the
hour yes, one key no". What is given up: an ID token that was stolen can again be
exchanged with a different key, as it could before this task, by someone who also
holds the exchange client's key, within a minute, for a target it was not yet
exchanged for.

Two smaller changes, from the plan: the refused-renewal log events are
`session_renewal_unavailable`, `session_renewal_refused` and
`session_renewal_signer_failed`, and there are five closing lines, not three.

