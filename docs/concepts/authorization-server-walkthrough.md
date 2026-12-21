# How the authorization server issues a DPoP token

Follow one request to `POST /token` from startup to issuance, through the
code. The caller is the [broker](../glossary.md#credential-broker), which has
just signed a lab user in at Keycloak. The authorization server (AS) verifies
the registered exchange client and the Keycloak ID token. DPoP adds a proof of
possession and ties the issued access token to the key that signed that proof.

The broker makes this request once for a model token and, in MCP mode, once
more with the same ID token for an MCP token. In a typed session it makes both
again at each renewal, with a new ID token.
[One request, end to end](request-walkthrough.md) shows where this step sits.

A **nonce** is a short-lived, unpredictable value issued by the server. The
client includes it in the next signed DPoP proof to show the proof was made
after the server issued the challenge. A valid nonce can be used in several
fresh proofs during its lifetime. Each proof has its own ID, which the server
checks for replay.

The diagram shows a first request that needs a nonce. If the client already
has a valid nonce for this endpoint and DPoP key, it can send a fresh
proof containing that nonce on the first attempt and go straight to exchange
validation.

```mermaid
sequenceDiagram
    participant C as Broker
    participant A as Authorization server
    participant D as SQLite replay database

    C->>A: Exchange form, client assertion, and signed proof without nonce
    A->>D: Record use of the authenticated client assertion
    A->>A: Verify proof signature, method, endpoint, and time
    A-->>C: 400 use_dpop_nonce with DPoP-Nonce
    Note over A,D: The challenge leaves the Keycloak ID token unspent

    C->>A: Same ID token, fresh client assertion, and fresh proof with nonce
    A->>D: Record use of the new client assertion
    A->>A: Verify proof and nonce, then validate the ID token and exchange policy
    A->>D: Begin transaction and record use of the proof and ID token
    A->>A: Recheck freshness and sign the token with cnf.jkt
    A->>D: Commit both records
    Note over A,D: The proof's record lasts about as long as the proof could be offered,<br/>the ID token's until about a minute after it expires.<br/>The sign-in's first use is remembered for a day
    A-->>C: Access token with token_type set to DPoP
```

## 1. Select the DPoP profile at startup

When `--dpop-nonce-key` is supplied with `--exchange-policy`, `create_app()`
loads the server's owner-only nonce key and creates a verifier for the
configured token endpoint. The AS discovery document advertises ES256 for
DPoP proofs. [AS startup and metadata](../../components/oauth-as/app.py) (`create_app`) · [Nonce key loading](../../components/oauth-as/dpop.py) (`nonce_key`)

### Who signs and who verifies

A private key creates a signature over the signed content. The corresponding
public key lets a verifier check that the signature was created by the
matching private key and that the signed bytes are intact. The signer keeps
the private key on its side of the connection. A verifier also needs a
reason to trust the public key for that particular job.

| Signed message | Who signs and with what | Who verifies and where the public key comes from |
|---|---|---|
| Client assertion | The broker signs with its registered RSA private key. | The AS uses the RSA public key registered for that exchange client. This authenticates the client. |
| DPoP proof | The broker signs with the session's P-256 private key: one it makes in memory, or with `--secure-signer` one that stays in the [signing helper's](signing-helper.md) hardware. | The AS verifies the proof with the public key carried in the proof's `jwk` header. This demonstrates possession of that key. The registered client assertion separately establishes who is allowed to request the exchange. |
| Keycloak ID token | Keycloak signs with its own private key. | The AS uses Keycloak's public signing keys from the configured, trusted JWKS endpoint. |
| Gateway access token | The AS signs with its own RSA private key. | The gateway uses the AS public signing keys from the pinned JWKS endpoint. This lets the gateway trust the token's claims, including its binding to the client's DPoP key. |

```mermaid
flowchart LR
    ClientPrivate["Client RSA private key<br/>Broker"]
    ClientPublic["Registered client RSA public key<br/>Authorization server"]
    ProofPrivate["DPoP P-256 private key<br/>Broker, or its signing helper"]
    ProofPublic["DPoP P-256 public key<br/>Carried inside each proof"]
    KeycloakPrivate["Keycloak private signing key<br/>Keycloak"]
    KeycloakPublic["Keycloak public signing key<br/>Keycloak JWKS"]
    ASPrivate["AS RSA private signing key<br/>Authorization server"]
    ASPublic["AS RSA public signing key<br/>AS JWKS"]

    ClientPrivate -->|"Signs client assertion"| Assertion["Client assertion"]
    Assertion -->|"AS verifies with"| ClientPublic
    ProofPrivate -->|"Signs a fresh proof"| Proof["DPoP proof"]
    Proof -->|"Keycloak, the AS or a gateway verifies with"| ProofPublic
    KeycloakPrivate -->|"Signs ID token"| ID["Keycloak ID token"]
    ID -->|"AS verifies with"| KeycloakPublic
    ASPrivate -->|"Signs access token"| Token["Gateway access token"]
    Token -->|"Gateway verifies with"| ASPublic

    classDef client fill:#dbeafe,stroke:#1d4ed8,color:#1e3a8a
    classDef proof fill:#ede9fe,stroke:#6d28d9,color:#4c1d95
    classDef keycloak fill:#ffedd5,stroke:#c2410c,color:#7c2d12
    classDef authority fill:#dcfce7,stroke:#15803d,color:#14532d
    class ClientPrivate,ClientPublic client
    class ProofPrivate,ProofPublic proof
    class KeycloakPrivate,KeycloakPublic keycloak
    class ASPrivate,ASPublic authority
```

Each color identifies a key pair. Blue is the registered exchange client
key pair, purple is the client's temporary DPoP key pair, orange is
Keycloak's signing key pair, and green is the AS signing key pair.
Private keys sign on the left. Verifiers use the corresponding public keys
on the right. The gateway also checks that the public key in the invocation
proof matches the thumbprint in the AS-signed access token.

The AS nonce uses a separate symmetric secret. The AS creates and checks
a message authentication code (HMAC) over the nonce data. The client
receives the nonce and includes it in a proof signed with its DPoP key.
[Nonce authentication](../../components/oauth-as/dpop.py) (`Verifier.nonce_mac`)

## HTTP headers at a glance

| Where | Header | Value or purpose |
|---|---|---|
| Broker → AS, `POST /token` | `Content-Type` | `application/x-www-form-urlencoded`. The Keycloak ID token and signed client assertion travel in form fields. |
| Broker → AS, `POST /token` | `DPoP` | A signed proof for the token endpoint. On retry, the JWT contains the AS nonce. |
| AS → broker, HTTP 400 nonce challenge | `DPoP-Nonce` | The AS nonce to include inside the next proof. The JSON response body contains `error=use_dpop_nonce`. |
| Broker → gateway, `POST /v1/messages` | `Authorization` | `DPoP <access-token>`. This carries the access token issued by the AS. |
| Broker → gateway, `POST /v1/messages` | `DPoP` | A fresh signed proof for the Messages endpoint. It includes `ath`, the hash of the access token, and the gateway nonce when available. |
| Broker → gateway, `POST /v1/messages` | `Content-Type` | `application/json` for the Messages request body. |
| Gateway → broker, HTTP 401 nonce challenge | `WWW-Authenticate` | `DPoP error="use_dpop_nonce"`. This tells the client to retry with a fresh proof and the supplied nonce. |
| Gateway → broker, HTTP 401 nonce challenge | `DPoP-Nonce` | The gateway nonce to include inside the next invocation proof. |

The MCP gateway's `POST /mcp` takes the same `Authorization` and `DPoP` headers
and answers with the same status and `DPoP-Nonce` header; its
`WWW-Authenticate` starts the same and adds `scope` and `resource_metadata`. The AS and each gateway issue separate nonces for their own
endpoints. The broker reads each `DPoP-Nonce` response header and puts its value in the `nonce`
claim of the next signed proof. The `jwk`, `alg`, and `typ` fields are JWT
headers inside the proof carried by the HTTP `DPoP` header.
[Exchange response handling](../../components/oauth-as/exchange.py) (`token_endpoint`) · [Gateway response handling](../../components/gateway/gateway.py) (`error_response`)

## 2. Authenticate the exchange client

`token_endpoint()` parses the OAuth form and passes all `DPoP` header values
to `Exchange.issue()`. Its first step, `authenticate()`, checks the registered
client's RS256 assertion and records its one-time use. Each exchange attempt,
including a nonce retry, needs a new client assertion. [Token endpoint](../../components/oauth-as/exchange.py) (`token_endpoint`) · [Client authentication](../../components/oauth-as/exchange.py) (`Exchange.authenticate`)

## 3. Verify the proof and challenge for a nonce

`Verifier.validate()` accepts a single proof header within the size limit.
It checks the proof type, ES256 signature, and embedded P-256 public key.
The proof must cover the configured `POST /token` endpoint and include a
fresh issuance time and proof ID. The verifier computes the public key's
thumbprint, called `jkt`. [Proof validation](../../components/oauth-as/dpop.py) (`Verifier.validate`)

A missing, expired, or mismatched nonce on an otherwise valid proof results
in `400 use_dpop_nonce` and a `DPoP-Nonce` response header. The AS authenticates
the nonce with its own secret and binds it to the endpoint and proof key.
A valid nonce skips the challenge. The broker starts each session with a new
DPoP key and no nonce, so its first exchange receives the challenge. It
remembers the latest nonce of each address, so the exchange for an MCP token
straight after passes at the first attempt. A nonce is good for a minute and
renewals come about three minutes apart, so each renewal's first exchange is
challenged again. An invalid client assertion or
invalid proof signature fails earlier and receives its own error.

On retry, the broker sends the original Keycloak ID token, a new client
assertion, and a new proof containing the nonce. [Nonce handling](../../components/oauth-as/dpop.py) (`Verifier.nonce_expiry`) · [Challenge response](../../components/oauth-as/exchange.py) (`token_endpoint`)

## 4. Record first use and issue the bound token

After proof validation, `Exchange.issue()` verifies the Keycloak ID token
and applies the exchange policy. The AS uses one SQLite transaction
in `auth-server-token-exchange-replay.sqlite3` to record both the proof ID's
first use with that key and the ID token's
first use. A duplicate reservation stops issuance. The AS rechecks freshness
and signs the token within the transaction. If signing fails, both records
roll back. The client assertion was consumed in its own earlier transaction.

The two records are kept for different lengths of time. A proof's record lasts
as long as the proof could be offered: 30 seconds, and a few seconds' margin. An ID token is recorded by
its own identifier (`jti`) until 60 seconds after it expires, so each ID token
gives one exchange per target.

The same transaction keeps a third record, of the sign-in and the key. Every ID
token Keycloak issues for one sign-in, the first and each one from a refresh,
carries the same session identifier (`sid`). At the first exchange of a sign-in
with a key the server writes down the time. A later ID token of that sign-in
with that key is refused (`invalid_request`; the log says `session_expired`) once an hour has passed
(`SESSION_LIFETIME`), and a token the server does issue never lasts past the
hour. This is what holds an interactive session to
[one hour](interactive-session.md#how-a-session-is-kept-alive). The record is per
key because Keycloak gives a second sign-in from the same browser the same
`sid`, and a second broker has a key of its own. A token without a key has no
such record.
The record is kept for a day, not removed at the hour: removed then, the next ID
token of the same sign-in would start a new hour.
[Exchange validation](../../components/oauth-as/exchange.py) (`Exchange.issue`) · [Replay transaction](../../components/oauth-as/exchange.py) (`ReplayStore.reserve`)

The AS returns the token after commit with `token_type=DPoP`.
`cnf` is the token's **confirmation** claim. Inside it, `jkt` means
**JSON Web Key (JWK) thumbprint**. In `{"cnf": {"jkt": "..."}}`, that value
is a base64url-encoded SHA-256 fingerprint computed from the client's
public DPoP key. It lets the AS name the key without embedding the
full public key in the access token.

On a later request, the gateway verifies the access token using the AS
public signing key. It also verifies the fresh proof using the public key
inside that proof and computes the key's thumbprint. It compares that
thumbprint to the AS-signed `cnf.jkt` to confirm the proof came from the
key the AS bound to the token.
[Token issuance and binding](../../components/oauth-as/exchange.py) (`mint` inside `Exchange.issue`)

The [challenge, binding, and replay test](../../components/oauth-as/tests/test_exchange.py) (`test_dpop_exchange_challenge_binding_and_replay`)
shows the initial nonce challenge, rejection of a reused client assertion,
successful issuance after retry, and rejection of a repeated proof.
