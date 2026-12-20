# The replay stores

Several things in the lab may be used once: a
[DPoP proof](../glossary.md#dpop-proof), the statement the broker signs to
identify itself, an [ID token](../glossary.md#id-token). "Once" needs a memory.
Each of three services keeps one, a small database called a replay store. This
page shows what each store records, for how long, and what a second use gets.

The short definition is in the
[glossary](../glossary.md#replay-protection). The code is `ReplayStore` in
[`exchange.py`](../../components/oauth-as/exchange.py), one class used by all
three services.

## Three stores, one for each service

```mermaid
flowchart LR
    B["Broker<br/>keeps no store"]
    subgraph as["Authorization server"]
        S1[("Its store:<br/>client statements · proofs ·<br/>ID tokens · sign-ins")]
    end
    subgraph g["Model gateway"]
        S2[("Its store:<br/>proofs")]
    end
    subgraph m["MCP gateway"]
        S3[("Its store:<br/>proofs")]
    end
    B -->|"exchange: statement,<br/>proof, ID token"| as
    B -->|"request: token, proof"| g
    B -->|"request: token, proof"| m
    classDef lab fill:#1e3a8a,stroke:#60a5fa,color:#fff
    classDef good fill:#14532d,stroke:#4ade80,color:#fff
    class B lab
    class S1,S2,S3 good
```

No two services share a store. Each is one SQLite file in a folder the service
is given when it starts: the authorization server's beside its keys, each
gateway's in the folder named by `--dpop-replay-dir`. The model gateway has no
store in Bearer mode, where nothing is used once.

## What is recorded, and for how long

Nothing is stored as it was sent. A store keeps a SHA-256 hash of a few values
together and the time until which the entry matters. An entry is removed once
that time has passed, with five seconds to spare, because whatever it stood for
would be refused as too old anyway.

| Recorded | By | Kept until | A second use gets |
|---|---|---|---|
| The broker's signed statement about itself (client assertion), by its identifier | Authorization server | The statement expires: at most a minute | Status 400, `invalid_client`; logged as `client_replay` |
| A proof at the token address, by its key and identifier | Authorization server | The proof is too old: 30 seconds from its time, or the end of its nonce if that is sooner | Status 400, `invalid_dpop_proof`; logged as `dpop_rejected` |
| An ID token, by its identifier, once for each kind of token | Authorization server | A minute after the ID token expires | Status 400, `invalid_request`; logged as `subject_replay` |
| A sign-in, by its session name and the key | Authorization server | A day | After an hour: status 400, `invalid_request`; logged as `session_expired` |
| A proof at the model gateway, by its key and identifier | Model gateway | As for a proof above | Status 401, `invalid_dpop_proof`; logged as `dpop_rejected` |
| A proof at the MCP gateway, by its key and identifier | MCP gateway | As for a proof above | The same |

The sign-in row is different from the others: it does not make a thing
single-use. It remembers when a sign-in was first exchanged with a key, so that
the authorization server can stop honouring it an hour later
([limitation](../limitations.md#who-can-get-a-key-or-a-token)).

An ID token is recorded once for a model token and once for an MCP token. That
is how one ID token yields one token of each kind and no more; a renewal in a
typed session brings a new ID token.

The proof at the token address and the sign-in are recorded in DPoP mode only.
In Bearer mode the authorization server asks for no proof and gives a sign-in
no hour.

## One step that cannot be done twice

"Have I seen this?" and "remember it" are one step. If they were two, two
requests with the same proof could both ask first and both be told no.

```mermaid
sequenceDiagram
    participant R1 as Request with proof P
    participant R2 as The same proof P, sent again
    participant S as Replay store
    R1->>S: reserve P
    R2->>S: reserve P
    Note over S: The store takes one request at a time,<br/>also across processes.
    S-->>R1: recorded: go on
    S-->>R2: already there: refused
```

The store does this with one database transaction for each request
(`reserve`): it removes entries that have expired, adds the new ones, and
fails if any was already there. A second process that wants the store waits up
to two seconds for the first. When a request records several things together,
as the exchange does with a proof, an ID token and a sign-in, they are recorded
all together or not at all.

The store also keeps the latest time it has seen. If the clock is found more
than five seconds behind that, it refuses, because entries are removed by time
and a clock set back could bring a used proof back to life.

## What a refused request uses up

Where in a request the recording happens decides whether a refused request has
spent anything.

| Service | Recorded when | So a request refused… |
|---|---|---|
| Authorization server | The client statement first, by itself; then the proof, the ID token and the sign-in together | …after the statement was accepted has used that statement up, whatever came next |
| Model gateway | Last, after the token, the proof, the policy and the request's form are checked | …before that has not used its proof; one that fails afterwards, at the model, has |
| MCP gateway | After the request is read and before the rule for the tool | …because the user may not use the tool has used its proof |

The broker makes a new proof for every request, so none of this costs it
anything. It matters to someone who captured a proof: there is no order of
events in which the same proof is accepted twice.

## What the store is not

- **Nonces are not stored.** A [nonce](../glossary.md#nonce) is worked out from
  a secret key file each service reads at start, and is good for a minute. A
  lost store has forgotten which proofs were used, so the two READMEs say to
  replace the nonce key as well: every proof made for an old nonce then fails.
- **Refresh tokens are not here.** Keycloak makes each refresh token single-use
  by itself. No store of the lab records one, and the broker keeps no store.
- **A token is not recorded at a gateway.** A gateway token may be used many
  times in its five minutes; it is the proof with it that is single-use.

## Private, and kept across a restart

A store is a file, so it survives a restart: a proof used before the service
stopped is still refused after it starts again. The folder must belong to the
user and be closed to everyone else, and so must the file; a store that does
not meet this is refused. A store that fails while a request is being served
gets status 503, never a pass.

## Where it is tested

| What | Test |
|---|---|
| A second use at the exchange, also after a restart | `test_exchange_replay_restart_and_diagnostics` in [`test_exchange.py`](../../components/oauth-as/tests/test_exchange.py) |
| One token of each kind from one sign-in | `test_one_sign_in_yields_one_token_per_target` in `test_exchange.py` |
| Two processes, one store | `test_exchange_replay_across_processes` in `test_exchange.py`; `test_gateway_dpop_replay_across_processes` in [`test_gateway.py`](../../components/gateway/tests/test_gateway.py) |
| A second use at the MCP gateway | `test_refuses_a_missing_wrong_or_replayed_proof` in [`test_mcp_gateway.py`](../../components/gateway/tests/test_mcp_gateway.py) |
| The hour of a sign-in, and old rows removed | `test_a_sign_in_is_honoured_for_one_hour_from_its_first_exchange` and `test_rows_of_old_sign_ins_are_removed` in [`test_oauth_as_orders.py`](../../components/oauth-as/tests/test_oauth_as_orders.py) |
| A store that fails, at the MCP gateway | `test_a_replay_store_that_fails_is_still_reported_as_the_replay_store` in `test_mcp_gateway.py` |

The store's rules are also checked on
[generated inputs](property-tests.md) and, for two requests arriving together,
[in every order on a model](model-checking.md) (`Replay.tla` and
`Sessions.tla`).

No test was found for the store's own refusal of a file or folder that is not
private. The same rule for the key folder, which the authorization server's
store shares, has one.
