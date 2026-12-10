# Probe: does Keycloak bind a refresh token to the DPoP key?

Run on 2026-12-09 against `quay.io/keycloak/keycloak:26.7.5`, the image the lab
uses, before the spec was written. It answers three of the points
[decision 0005](../../../../decisions/0005-sessions-renewed-with-a-key-bound-keycloak-refresh-token.md)
left to verify.

## How it was run

A scratch Keycloak on port 8090, over plain HTTP, with the realm in
[realm.json](realm.json): two public clients that differ in one setting, and a
session length of 75 seconds so that its end can be watched.
[probe.py](probe.py) signs in through Keycloak's real login form without a browser,
using the code flow with PKCE as the lab does, and makes its keys in memory. The
realm file was mounted from a folder under the home folder, and the container and
that folder were removed afterwards. Nothing from `~/secure-claude-lab` was used.

## What it showed

The client named `bound` has `dpop.bound.access.tokens` set to `true`; the client
named `optional` does not.

| Request | `bound` | `optional` |
|---|---|---|
| Redeem the sign-in code without a proof | refused: `DPoP proof is missing` | accepted, token type `Bearer`, refresh token names no key |
| Redeem the sign-in code with a proof | accepted, token type `DPoP`; the access token and the refresh token carry `cnf.jkt`, the key's thumbprint | the same |
| Use that refresh token without a proof | refused: `DPoP proof is missing` | refused, the same |
| Use it with a proof from another key | refused: `DPoP confirmation doesn't match DPoP proof` | refused, the same |
| Use it with a proof made for another address | refused: `DPoP HTTP URL mismatch` | refused, the same |
| Use it with a proof from the right key | accepted; a new refresh token, bound to the same key | the same |
| Use the same refresh token a second time | refused: `Maximum allowed refresh token reuse exceeded` | the same |
| Use the newer refresh token after that | refused: the reuse ended the whole session | the same |
| Use the refresh token of the sign-in that sent no proof, without a proof | not applicable | accepted |

What follows from it:

- **Keycloak binds a public client's refresh token to the key, and refuses a refresh
  without a proof from it.** Confirmed.
- **The binding is only as strong as the client setting.** Without
  `dpop.bound.access.tokens`, a sign-in that sends no proof gets a refresh token
  anyone can use. The lab's client must set it.
- **Keycloak's reply says `DPoP` where it says `Bearer` today.** The sign-in code
  refuses anything but `Bearer`, so it must change.
- **Keycloak did not ask for a server nonce** in any reply.
- **An ID token from a refresh carries no `nonce` claim.** The sign-in's ID token
  does. This is for `broker-token-refresh`: the authorization server requires the
  nonce today and keys its one-use record on it. The refreshed ID token does carry
  the same session identifier (`sid`) as the first.
- **Keycloak replaces the refresh token at each use** when the realm sets
  `revokeRefreshToken` to `true` and `refreshTokenMaxReuse` to `0`, and using an old
  one ends the session. Also for `broker-token-refresh`.
- **Keycloak enforces the session's length itself.** With `ssoSessionMaxLifespan`
  at 75 seconds, refreshes at 30 and 60 seconds were accepted and returned tokens
  that expire at second 75, not later; a refresh at 80 seconds was refused with
  `Token is not active`. So the one-hour limit can be Keycloak's setting. Also for
  `broker-token-refresh`.

## What it did not show

- The lab's Keycloak runs over HTTPS on port 8080; the probe used HTTP on 8090. The
  address a proof names differs accordingly. The task's live run covers the real
  address.
- Whether Keycloak can bind the sign-in code itself to the key (the `dpop_jkt`
  request parameter of RFC 9449). Not tried.
- A proof from the Secure Enclave helper. The probe's keys were software keys.
