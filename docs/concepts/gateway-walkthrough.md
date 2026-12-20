# How the gateway verifies a DPoP request

Follow one request to the model gateway's `POST /v1/messages`, through the
code. The caller is the [broker](../glossary.md#credential-broker), relaying a
request from Claude Code. It has already exchanged its Keycloak ID token
for an access token containing `cnf.jkt`, the thumbprint of its DPoP public
key ([how that token is issued](authorization-server-walkthrough.md)). The
gateway checks that the authorization server issued the token and
that the caller can sign a fresh proof with the corresponding private key.

The gateway has two backends, chosen at start: the mock model, or Amazon
Bedrock through an adapter. The checks are the same for both, with one more
for Bedrock in step 4. The [MCP gateway](mcp-gateway.md) is a separate program
that imports the token and proof checks described here.

```mermaid
sequenceDiagram
    participant C as Broker
    participant G as Model gateway
    participant A as Authorization server
    participant D as SQLite replay database
    participant M as Mock model, or Bedrock adapter

    C->>G: POST /v1/messages with bound token and proof
    opt Gateway needs current signing keys
        G->>A: Fetch pinned metadata and public keys over HTTPS
        A-->>G: Issuer metadata and JWKS
    end
    G->>G: Verify token, proof signature, key binding, and token hash
    G-->>C: 401 use_dpop_nonce with DPoP-Nonce
    Note over G,M: First request has no valid gateway nonce and never reaches the model

    C->>G: Same access token and a fresh proof with the gateway nonce
    G->>G: Verify token and proof, then check policy and request body
    G->>G: Bedrock backend only: check the request against the route
    G->>D: Record proof use atomically
    alt First use committed
        D-->>G: Proof use recorded
        G->>M: Forward, with no token or proof of the caller's
        M-->>G: JSON or SSE
        G-->>C: JSON or SSE
    else Proof already used
        D-->>G: Duplicate proof
        G-->>C: 401 invalid_dpop_proof
    else Replay database unavailable
        G-->>C: 503 with a sanitized error
    end
```

## 1. Enable DPoP at startup

`create_app()` requires both the gateway nonce key and replay directory to
enable DPoP. The nonce key authenticates gateway challenges. The SQLite
database, `llm-gateway-request-proof-replay.sqlite3`, records which proofs
the gateway has already used. Both belong to
the gateway. The authorization server uses its own nonce key and replay
state. [Gateway startup](../../components/gateway/gateway.py) (`create_app`)

## 2. Verify the access token

The Messages route expects `Authorization: DPoP <access-token>`. It
validates the AS signature using trusted public keys and checks the token's
type, issuer, audience, expiration, and `cnf.jkt` field. The gateway pins
where it fetches AS metadata and keys and checks that the metadata advertises
the lab's DPoP algorithm. The token's `kid` selects a key from the trusted
set. [Credential parsing and token validation](../../components/gateway/gateway.py) (`access_credential` and `validate_access_token`) · [Signing trust](../../components/gateway/gateway.py) (`Trust`)

## 3. Verify the proof and challenge for a nonce

The separate `DPoP` header carries a signed JWT. The shared verifier checks
its signature using the embedded P-256 public key and confirms its method,
endpoint, and freshness. The thumbprint of that key must match `cnf.jkt`.
The proof's `ath` must also match the hash of the exact access token in the
request. The key check ties the proof to the token's designated holder.
The hash check ties the proof to this particular token.
[Shared proof verifier](../../components/oauth-as/dpop.py) (`Verifier.validate`)

If the proof otherwise passes but needs a valid gateway nonce, the
gateway returns HTTP 401 with `WWW-Authenticate: DPoP error="use_dpop_nonce"`
and a `DPoP-Nonce` header. The broker retries with the same access token and
a new proof containing the gateway nonce and a new proof ID. The challenge
does not record proof use or dispatch inference.
[Gateway route and challenge](../../components/gateway/gateway.py) (`messages`)

## 4. Authorize the request and record proof use

After validating the proof, the gateway checks the client and scope, then
validates the request body. On the Bedrock backend it then asks the adapter
whether the one route allows the request (`prepare`): an image, thinking, or
more output than the route's limit is refused here with status 400, logged as
`bedrock_request_rejected`. All of this comes before the proof is recorded, so
a request refused up to this point has not used its proof up.

`record_proof()` checks the time again and
commits a replay record keyed by the verifier namespace, proof key
thumbprint, and proof ID. Concurrent copies compete for the same unique
record. Once one succeeds, other copies cannot trigger another model call.
[Policy and replay recording](../../components/gateway/gateway.py) (`enforce_policy` and `record_proof`) · [The route's check](../../components/gateway/bedrock.py) (`prepare`) · [SQLite transaction](../../components/oauth-as/exchange.py) (`ReplayStore.reserve`)

## 5. Forward to the model and return the response

Only after commit does the gateway forward the request. The access token and
proof stay at the gateway boundary: neither backend is sent them. A timeout or
a caller who leaves after commit leaves the proof spent, and a subsequent
invocation requires a new proof.

**The mock model.** `Invocation` constructs upstream headers with the separate
mock credential and returns either JSON or an incremental SSE stream.
[Mock forwarding](../../components/gateway/gateway.py) (`Invocation.open_upstream` and `Invocation.forward`)

**Bedrock.** `BedrockInvocation` hands the request to the adapter inside the
same process, with the gateway's request ID and no credential: the adapter
calls Bedrock with the AWS credentials of the host's own role. The adapter
turns the request into Bedrock's form and the reply back into the form Claude
Code expects, serves one request at a time, and answers with a status the
gateway passes on when Bedrock refuses.
[Bedrock forwarding](../../components/gateway/gateway.py) (`BedrockInvocation.open_upstream`) · [The adapter](../../components/gateway/bedrock.py) (`BedrockTransport`).
[A streamed text reply from Bedrock](bedrock-text-stream.md) and
[a tool call through the adapter](tool-call-on-bedrock.md) follow a request
from there.

The [challenge and restart test](../../components/gateway/tests/test_gateway.py) (`test_dpop_gateway_challenge_concurrent_use_restart_and_diagnostics`)
shows the nonce retry, a successful stream with a new proof, and rejection
of a used proof after restart. The
[cross-process test](../../components/gateway/tests/test_gateway.py) (`test_gateway_dpop_replay_across_processes`)
checks that two gateway processes sharing replay state dispatch only one
mock call for the same proof. The Bedrock branch has its own tests in
[`test_bedrock.py`](../../components/gateway/tests/test_bedrock.py), with a
stand-in for Bedrock.
