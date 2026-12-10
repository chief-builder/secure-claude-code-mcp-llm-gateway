# Probe: what a refreshed ID token carries, and what stops a refresh

Run on 2026-12-10 against `quay.io/keycloak/keycloak:26.7.5`, the image the lab
uses, before the spec was written. It continues the
[probe of `signer-keycloak-endpoint`](../../signer-keycloak-endpoint/probe/README.md),
which showed that the refresh token is bound to the key, is replaced at each use,
and stops at the session's end.

## How it was run

A scratch Keycloak on port 8090, over plain HTTP, with the realm in
[realm.json](realm.json): the lab's own realm file with refresh tokens switched on,
`revokeRefreshToken` set, a session length of one hour, and plain HTTP allowed.
[probe.py](probe.py) signs in through Keycloak's real login form without a browser
and makes its keys in memory. A throwaway administrator account, made for this
container only, disabled a user and ended a session. The realm file was mounted
from a folder under the home folder; the container and that folder were removed
afterwards. Nothing from `~/secure-claude-lab` was used.

## What it showed

| Question | Answer |
|---|---|
| What names one ID token? | Every ID token carries a `jti`, and the three seen in one session (the sign-in's and two refreshes) all differ. |
| What names the sign-in? | `sid`, the same in all three, and different between two sign-ins by one person. |
| Does a refreshed ID token carry `nonce`? | No, as the earlier probe found. The sign-in's does. |
| Does any ID token say when the person signed in (`auth_time`)? | No. The lab's client has no scopes that add it. |
| Other claims of a refreshed ID token | `iss`, `aud`, `azp`, `typ` of `ID`, `sub`, `iat`, `exp` (300 seconds after `iat`), `at_hash`: the same set as the sign-in's, less `nonce`. |
| Can the broker read whether a refresh token names a key? | Yes. It is a signed token whose claims can be read, with `typ` of `Refresh`, the `sid`, and `cnf.jkt`, the key's thumbprint. |
| How long does an unused refresh token last? | 1,800 seconds (`refresh_expires_in`), Keycloak's default idle time for a session. |
| The person is disabled at Keycloak | The next refresh is refused: `invalid_grant`, `User disabled`. |
| Is a refused refresh used up? | No. After the person was enabled again, the same refresh token was accepted. |
| An administrator ends the session | The next refresh is refused: `invalid_grant`, `Session not active`. |

What follows from it:

- **The authorization server can accept each ID token once by its `jti`**, and can
  tell which sign-in it belongs to by its `sid`.
- **The authorization server cannot read the sign-in's time from an ID token.** If
  it is to hold a one-hour limit of its own, it must remember when it first saw the
  `sid`.
- **Trying a refused renewal again is safe**: a refusal does not use the refresh
  token up.
- **Disabling a person at Keycloak ends the session within one token's life**, as
  decision 0005 expected.

## What it did not show

- A reply that Keycloak sent and the broker never received. Keycloak has then
  replaced the refresh token, and the broker's next try offers the old one, which
  the earlier probe showed ends the whole session. Not tried here.
- The lab's real address (HTTPS on port 8080) and a proof from the Secure Enclave
  helper. The task's live run covers both.

## Second part, after the verifier's pass

Run the same day, the same way, with [probe2.py](probe2.py). The verifier pointed
out that the first part's "two sign-ins by one person" shared no browser cookies,
and a person's browser does keep them.

| Question | What Keycloak did |
|---|---|
| Two sign-ins from one browser, each with its own key: one `sid` or two? | One. Keycloak did not ask for the password the second time, and both ID tokens carry the same `sid`. Only `jti`, `nonce` and `at_hash` differ between them. |
| Does asking Keycloak to make the person sign in again (`prompt=login`) give a new `sid`? | No. The same `sid`, and the first sign-in's refresh token still works. |
| What tells the two apart in the refresh tokens? | `cnf` (the key), `jti` and `reuse_id`. Nothing in an ID token names the one authorization it came from. |
| Do `jti` and `sid` fit the pattern the authorization server allows? | Yes. `jti` has the form of a UUID; `sid` is 24 letters and digits. |

So "one `sid`, one key" at the authorization server refuses a second broker or
`lab_invoke.py` run from the same browser, because each run makes its own key.

