# One request, end to end

This page follows a single prompt from sign-in to the model's reply and names the
code that handles each step. Unfamiliar terms are in the [glossary](../glossary.md).

```mermaid
sequenceDiagram
    participant CC as Claude Code
    participant B as Broker
    participant KC as Keycloak
    participant AS as Authorization server
    participant GW as Model gateway
    participant M as Mock or Bedrock
    B->>KC: 1. Browser sign-in (PKCE), redeemed with a DPoP proof
    KC-->>B: ID token
    B->>AS: 2. Token exchange + client assertion + DPoP proof
    AS-->>B: Nonce challenge
    B->>AS: Retry with nonce
    AS-->>B: Access token bound to the DPoP key
    B->>CC: 3. Launch with a local URL and session secret
    CC->>B: 4. POST /v1/messages (session secret)
    B->>GW: 5. Same body + access token + fresh DPoP proof
    GW-->>B: Nonce challenge
    B->>GW: Retry with nonce
    GW->>M: 6. Forward
    M-->>GW: Reply
    GW-->>B: Reply
    B-->>CC: Reply
```

## 1. Sign in

The broker first creates a P-256 key for this session, in memory or in the Secure
Enclave. It opens the system browser at Keycloak and waits on a one-time loopback
callback. It sends a PKCE challenge, a random `state` and a random `nonce`, and
checks all three when the browser returns. It then redeems the authorization code,
with a DPoP proof signed with the session key, which Keycloak requires, and
validates the ID token: signature, issuer, audience, lifetime and nonce.

Code: [`oauth-lab/login.py`](../../components/oauth-lab/login.py),
[`oauth-lab/oidc.py`](../../components/oauth-lab/oidc.py)

## 2. Exchange the ID token for a gateway token

The broker posts to the authorization server's token endpoint with three things: the
ID token, a client assertion signed with the exchange client's RSA key, and a DPoP
proof signed with the same session key.

The authorization server authenticates the client, checks the proof, and answers the
first attempt with a nonce challenge. On the retry it verifies the ID token against
Keycloak's published keys, checks its policy, records the ID token and the proof as
used, and signs an access token. That token names the gateway as its audience, lasts
at most five minutes, and carries the thumbprint of the session key.

Code: [`gateway/lab_invoke.py`](../../components/gateway/lab_invoke.py) (client side),
[`oauth-as/exchange.py`](../../components/oauth-as/exchange.py),
[`oauth-as/dpop.py`](../../components/oauth-as/dpop.py).
Detail: [authorization server walkthrough](authorization-server-walkthrough.md)

## 3. Launch Claude Code

The broker checks the returned token itself, then starts a listener on a random
loopback port and launches Claude Code as a child process. The child gets a
minimal environment: the listener's URL as `ANTHROPIC_BASE_URL`, a random secret as
`ANTHROPIC_AUTH_TOKEN`, a temporary configuration directory, switches that turn off
telemetry and updates, and a few basics such as `HOME` and `PATH`. It never receives the gateway token, the session key or any
AWS credential.

Code: [`broker/broker.py`](../../components/broker/broker.py)

## 4. Claude Code calls the broker

Claude Code sends an ordinary Messages request to the local listener. The broker
checks the `Host` header, refuses forwarded or browser-originated requests, compares
the secret, and confirms the session has not expired.

## 5. The broker calls the gateway

The broker forwards the body over HTTPS with the access token in the `Authorization`
header and a newly signed proof in the `DPoP` header. The proof covers this request
only: its method, its URL, the time, a unique identifier, the gateway's nonce and a
hash of the access token.

The gateway verifies the token's signature and claims, checks that the proof was
signed by the key the token names, answers a missing or stale nonce with a challenge,
applies its policy, and records the proof so it cannot be used again.

Code: [`gateway/gateway.py`](../../components/gateway/gateway.py).
Detail: [gateway walkthrough](gateway-walkthrough.md)

## 6. Inference and the way back

With the mock backend the gateway forwards the request to the mock with its own
separate credential. With the Bedrock backend it translates the request to the
Converse API and signs it with the host's instance-role credentials. The reply is
returned on the same connections, as JSON or as a server-sent event stream, and the
broker relays it to Claude Code.

Code: [`gateway/bedrock.py`](../../components/gateway/bedrock.py),
[`mock-llm/app`](../../components/mock-llm/app)

## Two requests at once

The broker takes one request at a time. A second one, to either gateway, waits until the
first reply is complete.

```mermaid
sequenceDiagram
    participant CC as Claude Code
    participant B as Broker
    participant GW as Model gateway
    participant MG as MCP gateway
    CC->>B: Model request
    B->>GW: Token + proof
    CC->>B: MCP request
    Note over B: Waits for its turn.<br/>Its 35 seconds are already running.
    GW-->>B: Reply, piece by piece
    B-->>CC: Reply, piece by piece
    Note over B: Reply complete: the next may go
    B->>MG: Token + proof
    MG-->>B: Reply
    B-->>CC: Reply
```

| What the rule might protect | Is it needed for that? |
|---|---|
| A proof used twice | No. Each proof has its own random identifier |
| A nonce mixed up between two requests | No. The gateway accepts any nonce it gave this key in the last minute, as often as it is used |
| An old token with a proof for a new one, during a renewal | No. Each request reads its token once and makes its proof for that one |
| Two model requests meeting at the Bedrock adapter | Yes, for requests sent at once: the adapter serves one at a time and refuses a second. Not after an interrupted one: the adapter stays busy until Bedrock answers it, and the next request can be refused |
| A signer that has just failed being asked again | Yes. A request that waited looks at the session again first |

The first three were tried with the rule taken out: 80 requests, four at a time and none
with a nonce, were all accepted, and so were 80 more with the tokens replaced between a
proof and its request
([record](../../workflow/releases/0.17.0/broker-timing/outcome.md#is-the-lock-needed)).
What the rule costs in time is in
[the broker's README](../../components/broker/README.md#what-it-costs-in-time).

## What a thief would need

The [threat model](../threat-model.md) has every attacker, with the test behind each answer.

| Stolen item | Enough to call the model? |
|---|---|
| The session secret Claude Code holds | Only through the broker, on the same machine, until the session ends |
| The gateway access token | No. Each request also needs a proof signed by the session key |
| The token and one captured proof | No. The proof is single-use and tied to one nonce |
| The ID token | Only with the exchange client's key as well, within a minute, and only for a kind of token it has not already been exchanged for: at most one model token and one MCP token |
| The refresh token of an interactive session | No. Keycloak asks for a proof signed by the session key, and replaces the refresh token at each use |
| The session key (software signer) | Yes, together with the token, for up to five minutes; with the refresh token as well, until the sign-in is an hour old. The Secure Enclave signer prevents the key being copied |
