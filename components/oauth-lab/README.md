# Keycloak sign-in

## What it is

The lab's identity provider and a small native client for it. Keycloak runs in
Docker with two synthetic users. The client opens the system browser, signs the user
in with OpenID Connect and PKCE, and validates the ID token that comes back. The
request that redeems the sign-in code carries a DPoP proof, and Keycloak refuses a
sign-in without one ([diagram](../../docs/concepts/tokens-and-modes.md#the-sign-in-at-keycloak-is-tied-to-the-key-too)). It
reports only whether sign-in succeeded. This is Component 2A of the build.

## Run it

The [quickstart](../../docs/quickstart.md) creates the lab's certificates and starts
Keycloak (steps 1 to 3). With that done and the lab paths loaded, sign in from this
directory:

```sh
uv run python login.py --ca-file "$LAB_TLS_DIR/ca.pem"
```

Sign in as `synthetic-employee` with `synthetic-local-only`. The terminal prints
`component_02a_login_succeeded` after the token is verified. Run it again in the
same browser profile to see the existing session reused. Ctrl-C cancels a pending
sign-in and closes the callback listener.

The browser does not know the lab's certificate authority. Either continue past the
warning for `127.0.0.1:8080`, or use a dedicated browser profile that trusts
`$LAB_TLS_DIR/ca.pem`; set Python's `BROWSER` variable to a launcher for that
profile if it is not your default. Remove the trust and clear the profile when you
finish.

Stop Keycloak with `docker compose down`. Its database lives in the container, so
this also resets the realm. Run it before bringing Keycloak up again after a change
to `realm.json`.

A Keycloak container created before the realm required DPoP keeps the old realm.
A fixed prompt does not fail: the sign-in sends its proof and Keycloak accepts it, but that
Keycloak also accepts a sign-in that sends none, and nothing in the lab reports the
difference. It also issues no refresh token, so the broker refuses to start an
interactive session and says why. After updating a clone, stop Keycloak as above
and bring it up again.

## Test it

```sh
uv run python -m pytest -q
```

The 23 live protocol tests run whenever `LAB_TLS_DIR` is set, so the result depends
on your terminal:

- lab paths loaded and Keycloak up: 166 passed;
- `LAB_TLS_DIR` unset: 143 passed and 23 skipped;
- lab paths loaded but Keycloak stopped: the 23 fail. Run `unset LAB_TLS_DIR` first.
 Do not run
the tests during an interactive sign-in, because both use callback port 8766.

## How it works

- [`oidc.py`](oidc.py) — pinned discovery, key loading, code redemption with a DPoP
  proof, and ID token validation. `Keycloak` is given the session's proof maker; when
  it is given none, it makes a key of its own for the one sign-in (`SignInKey`).
- [`login.py`](login.py) — the one-time loopback callback listener and the checks on
  what the browser returns.
- [`realm.json`](realm.json) — the realm, the public client, which must send a DPoP
  proof, and the two synthetic users. A sign-in lasts one hour at most, and the
  client gets a refresh token that works once and only with the sign-in's key.
- [`compose.yaml`](compose.yaml) and [`make-lab-tls.sh`](make-lab-tls.sh) — Keycloak
  over HTTPS with a throwaway certificate authority.
- [Design spec](../../docs/component-02/design-spec.md) and the
  [acceptance report](../../docs/component-02/acceptance-report-2a.md).

## Limits

- Keycloak is on `127.0.0.1:8080` unless the lab is
  [run on other addresses](../../docs/other-addresses.md). The callback is always
  `127.0.0.1:8766`, and every listener is on loopback.
- Two synthetic users, `synthetic-employee` and `synthetic-analyst`, whose one
  password is in the repository. Never add real accounts.
- Keycloak runs in development mode with a disposable database.
- Certificates last seven days.
- The sign-in code is not tied to the DPoP key, only to the PKCE verifier. Run from
  this directory, the sign-in uses a software key that lives for one sign-in, so here
  the proof shows the protocol and protects nothing lasting.
- If Keycloak ever asks for a server nonce in the proof, the sign-in fails; the lab's
  Keycloak does not ask.
