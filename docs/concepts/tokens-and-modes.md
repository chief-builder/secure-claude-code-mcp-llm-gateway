# Tokens and modes

Two ideas that are easy to mix up: the **mode** the lab runs in, which decides
whether a token is tied to a key, and the **kind** of token, which decides which
gateway will accept it. Unfamiliar terms are in the [glossary](../glossary.md).

## Bearer mode and DPoP mode

The authorization server and the gateway are each started in one of two modes. The
mode is chosen by name at startup, and neither service starts without a choice:
the DPoP options turn DPoP on, and `--allow-bearer` asks for Bearer mode. Leaving
both out is refused, so nobody runs without the protection by forgetting an
option. Both services must use the same mode.

```mermaid
flowchart TD
    S["Service is started"] --> Q{"Which options were given?"}
    Q -->|"DPoP options only"| D["DPoP mode"]
    Q -->|"--allow-bearer only"| B["Bearer mode"]
    Q -->|"Neither"| R["Refuses to start<br/>and names both choices"]
    Q -->|"Both"| R
```

The DPoP options are `--dpop-nonce-key` on the authorization server, and
`--dpop-nonce-key` with `--dpop-replay-dir` on the gateway. An authorization
server started without an exchange policy issues no tokens and has no mode.

In **Bearer mode** a token works for whoever holds it.

```mermaid
sequenceDiagram
    participant C as Lab client
    participant AS as Authorization server
    participant GW as Model gateway
    participant T as Thief with a copied token
    C->>AS: Sign-in token and client assertion
    AS-->>C: Access token, type Bearer, not tied to any key
    C->>GW: Request with Authorization Bearer token
    GW-->>C: Accepted
    T->>GW: Same token, sent from elsewhere
    GW-->>T: Accepted, the gateway cannot tell the difference
```

In **DPoP mode** the token names a key, and every request must be signed with it.

```mermaid
sequenceDiagram
    participant C as Lab client holding key K
    participant AS as Authorization server
    participant GW as Model gateway
    participant T as Thief with a copied token
    C->>AS: Sign-in token, client assertion, and a proof signed with K
    AS-->>C: Access token, type DPoP, naming K
    C->>GW: Request with Authorization DPoP token, plus a fresh proof signed with K
    GW-->>C: Accepted, the proof matches the key the token names
    T->>GW: Same token, but no key K to sign a proof
    GW-->>T: Refused
```

| | Bearer mode | DPoP mode |
|---|---|---|
| Started with | `--allow-bearer` on both services | The DPoP options on both services |
| Token type | `Bearer` | `DPoP` |
| Token names a key | No | Yes, in its `cnf.jkt` claim |
| Each request carries | The token | The token and a fresh signed proof |
| A copied token alone | Works | Is useless |
| Model tokens issued | Yes | Yes |
| MCP tokens issued | **Never** | Yes, for listed users |

Bearer mode exists so the lab can show the system with and without the protection
([what a thief can try, and the test for each](../threat-model.md#someone-who-copied-a-gateway-token)).
The quickstart uses DPoP mode. The MCP gateway, the Bedrock backend and the broker
have no Bearer mode at all.

The last row is a deliberate rule. A token for the MCP gateway that could be copied
and replayed would defeat the purpose of that gateway, so the authorization server
refuses to create one at all unless it is running in DPoP mode and can tie the
token to a key.

### What the token is called, and what is still a bearer credential

In DPoP mode the access token is called a **DPoP-bound access token**, or more
generally a *sender-constrained* token: it only works for the sender who holds the
key it names. It is the same kind of signed document as in Bearer mode, with one
extra claim naming the key, and it is sent with the word `DPoP` in place of
`Bearer`. The gateway refuses it if it arrives labelled `Bearer`, so it cannot be
downgraded.

DPoP mode protects the access token. A few other credentials in the lab still work
for whoever holds them, each limited in another way:

| Credential | Where it travels | What limits it |
|---|---|---|
| Sign-in token from Keycloak | Broker to authorization server | Accepted for one minute, once per kind of token, and only alongside the exchange client's signed assertion |
| Session secret | Claude Code to the broker | Random, valid for one broker session, and only on the Mac's own loopback address |
| The gateway's credential for the mock | Gateway to the mock model | Known only to those two services, on loopback |
| Keycloak's own access token | Returned at sign-in | Tied to the key that signed in (see below), not used by the lab, and discarded |

## The sign-in at Keycloak is tied to the key too

The key does not first appear at the authorization server. When the lab hands the
sign-in code to Keycloak, that request already carries a proof signed with the
session's key, and Keycloak ties what it issues to that key. Keycloak is set to
refuse a sign-in that carries no proof.

```mermaid
sequenceDiagram
    participant B as Browser
    participant C as Broker holding key K
    participant KC as Keycloak
    participant AS as Authorization server
    participant T as Someone with a copied sign-in code
    C->>B: Opens the sign-in page
    B->>KC: The user signs in
    KC-->>B: Sign-in code, sent back to the broker
    B-->>C: Sign-in code
    C->>KC: Sign-in code, PKCE verifier, and a proof signed with K
    KC-->>C: Sign-in token, plus a Keycloak access token of type DPoP naming K
    T->>KC: A sign-in code, but no proof
    KC-->>T: Refused, a proof is missing
    C->>AS: Sign-in token, client assertion, and a proof signed with K
    AS-->>C: Access token, type DPoP, naming K
```

With the hardware key, the Secure Enclave helper signs this proof as it signs the
others; Keycloak's token address is on the helper's list.

The lab discards Keycloak's access token. What the binding protects is the
refresh token Keycloak issues with it: an interactive session keeps that token to
get its next tokens, and it does not work without the key
([how a session is kept alive](interactive-session.md#how-a-session-is-kept-alive),
[decision 0005](../../workflow/decisions/0005-sessions-renewed-with-a-key-bound-keycloak-refresh-token.md)).

Three commands have no session key: the stand-alone sign-in (`login.py`), the token
exchange check (`lab_exchange.py probe`) and `lab_invoke.py` in Bearer mode. Each
makes a key in memory for its one sign-in and throws it away. Bearer mode's gateway
token is still a bearer token.

Two limits. The sign-in code itself is not tied to the key; PKCE ties it to the
program that started the sign-in. And the sign-in token (the ID token) is not tied
to a key either: it is limited as the table above says.

## Two kinds of token from one sign-in

The authorization server issues two kinds of access token. Each names one gateway
as its audience and carries one scope, and each gateway accepts only its own kind.

```mermaid
flowchart TD
    ID["Sign-in token from Keycloak"]
    AS["Authorization server"]
    MT["Model token<br/>audience: urn:lab:llm-gateway<br/>scope: llm:invoke"]
    XT["MCP token<br/>audience: https://127.0.0.1:8083/mcp<br/>scope: mcp:invoke"]
    LG["Model gateway"]
    MG["MCP gateway"]
    ID -->|"exchanged once per kind"| AS
    AS -->|"asked for with audience"| MT
    AS -->|"asked for with resource, DPoP mode only,<br/>user must be listed in the policy"| XT
    MT -->|"accepted"| LG
    XT -->|"accepted"| MG
    MT -.->|"refused"| MG
    XT -.->|"refused"| LG
```

One sign-in can be exchanged once for each kind, so the broker gets both without
sending the user through the browser twice. A second request for the same kind is
refused as a replay.

Whether a user may have an MCP token at all is decided here, by the `mcp_subjects`
list in the exchange policy. Which tools that user may call is decided by the
MCP gateway, on every request ([how](mcp-gateway.md)).

Code: [`oauth-as/exchange.py`](../../components/oauth-as/exchange.py) issues both
kinds; [`gateway/gateway.py`](../../components/gateway/gateway.py) checks the
audience and scope of what it is given.
