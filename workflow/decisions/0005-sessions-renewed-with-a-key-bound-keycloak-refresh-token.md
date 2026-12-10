# ADR-0005: A session is renewed with a Keycloak refresh token bound to the DPoP key

Date: 2026-12-09
Status: **accepted**

**Context.** An access token lasts five minutes, and the authorization server
accepts a sign-in once for each target. So an interactive session ends after five
minutes: when the token runs out, the broker has nothing left to offer. Release
0.10.0 is about a person working for longer than that. The question was what the
broker presents to get the next token.

Refresh tokens are switched off on purpose today: the realm sets
`use.refresh.tokens` to `false`, and `login.py` refuses a reply from Keycloak that
contains one.

**Decision.** Made by the owner on 2026-12-09, who chose the well-trodden path over
the smaller change.

- Keycloak issues a refresh token at sign-in. The broker keeps it in memory only,
  never in a file, and never gives it to Claude Code.
- To renew, the broker sends the refresh token to Keycloak, receives a fresh ID
  token, and exchanges it at the authorization server exactly as it exchanges the
  first one. Keycloak is asked every time, so a user disabled there loses the
  session within five minutes.
- The refresh token is bound to the DPoP key, as RFC 9449 describes for a public
  client, which the lab's Keycloak client is. The sign-in and every renewal carry a
  proof from the key, so the Secure Enclave helper also signs for Keycloak's token
  address. Keycloak replaces the refresh token at each use. The owner confirmed
  this point separately the same day: the alternative, a refresh token anyone
  holding it can use, is the weakness this project exists to remove.
- One sign-in keeps a session going for at most one hour. Then the person starts
  the broker and signs in again.
- If a renewal fails, the broker tries again while the current token is valid. If
  none succeeds, the session ends when that token expires, as it does today, with a
  line that says why and an audit event. A laptop that sleeps past the token's end
  has ended its session.

**Alternatives considered.**

- *The current access token as the subject of a new token exchange, with a proof
  from the same key.* The smallest change and nothing new to steal. A valid RFC 8693
  request, but the RFC is written for delegation and impersonation, not for
  renewing one's own token, and no product was found that documents it for that.
  Keycloak's own token exchange refuses a DPoP-bound subject token. A reader could
  not reproduce it on a stock product.
- *A refresh token issued by the lab's authorization server.* RFC 8693 allows the
  exchange reply to carry one, and the existing replay store could make it
  one-use. But RFC 9449 does not describe binding the refresh token of a client
  that authenticates with its own key to the DPoP key, so that binding would be the
  lab's own addition, and Keycloak would not be asked again during the session.
- *A Keycloak refresh token without key binding.* Needs no change to the signing
  helper. Someone who copies it and the client's key file gets tokens tied to a key
  of their own.
- *A longer-lived access token.* One constant, and it gives up short-lived tokens.
- *Signing in again in the browser when a renewal fails.* Friendlier, but a second
  sign-in while Claude Code has the terminal. Not filed; raise it if the one-hour
  end proves annoying.

**Consequences.**

- The realm file, the sign-in code and its "no refresh token" check change. That
  reverses a deliberate setting.
- The authorization server's rule "a sign-in is accepted once per target" must
  become a rule that accepts each fresh ID token of a sign-in once. A change to an
  accepted security check, so its plan needs approval and a live run.
- The Swift helper's list of addresses it signs for gains Keycloak's token address.
  Key-handling code, so its plan needs approval, and its hardware tests do not run
  in CI.
- Each renewal is two requests, one to Keycloak and one or two to the
  authorization server (a model token, and an MCP token in MCP mode).
- The refresh token is a new secret in the broker's memory for up to an hour. It
  does not work without the key.

**Still to verify, when the tasks are specified.** Each by a probe against the
lab's Keycloak (26.7.5), not by reading.

- That Keycloak binds a public client's refresh token to the DPoP key and refuses
  a refresh without a proof from it. Its documentation says so; DPoP has been
  supported since 26.4.
- Whether an ID token from a refresh carries the sign-in's `nonce`. One report says
  Keycloak 25 and later leave it out, as OpenID Connect recommends. The
  authorization server requires the nonce today and keys its one-use record on it,
  so the answer decides what the new record is keyed on.
- Where the one-hour limit is enforced. The usual place is Keycloak's own session
  length (`ssoSessionMaxLifespan`, 36,000 seconds today), which the authorization
  server's `SESSION_LIFETIME` mirrors.
- The exact wording of RFC 9449 on refresh tokens of public and confidential
  clients, which this record gives from memory.
- Whether the authorization server should also insist that every exchange of one
  sign-in uses the same DPoP key.
- Whether Bearer mode, the "without the protection" comparison, renews at all. The
  first version renews in DPoP mode only.

**Note, 2026-12-10: built in `broker-token-refresh`, and what was found.** The
open points above were settled by a probe against Keycloak 26.7.5 and by the
build ([task record](../releases/0.11.0/broker-token-refresh/probe/README.md)):

- Keycloak does bind the refresh token to the key and refuses a refresh with a
  proof from another key or with none.
- A refreshed ID token carries no `nonce`. Every ID token has its own `jti`, and
  all of one sign-in share a `sid`. The one-use record is now keyed on `jti`.
- The hour is enforced twice: by Keycloak's `ssoSessionMaxLifespan`, now 3,600
  seconds, and by the authorization server, which counts an hour from the first
  exchange of a sign-in with a key. It remembers that first exchange for a day, because a record
  removed at the hour would let the next ID token start a new hour.
- The authorization server does not insist that every exchange of one sign-in
  comes with a proof from the same key. It was built that way first, and the
  verifier showed why it cannot hold: Keycloak gives every sign-in from one
  browser the same `sid`, also when asked to make the person sign in again, and
  each broker makes its own key, so the second broker within the hour was
  refused. The owner chose on 2026-12-10 to count the hour for each sign-in and
  key. A stolen ID token is therefore no harder to use than before this
  decision: it still needs the exchange client's key, within a minute, for a
  target it was not yet exchanged for.
- The broker has no Bearer mode, so the question of renewing there did not arise.
- A refusal ends renewal; the session runs on until its tokens expire.

**What was read.** Search results on 2026-12-09 for
[RFC 8693](https://www.rfc-editor.org/rfc/rfc8693),
[RFC 9449](https://www.rfc-editor.org/rfc/rfc9449), Keycloak's guides to
[token exchange](https://www.keycloak.org/securing-apps/token-exchange) and
[DPoP](https://www.keycloak.org/securing-apps/dpop), and the token exchange
documentation of Okta, Auth0, Ping, IBM Verify and Microsoft Entra. The RFCs' full
text was not re-read.
