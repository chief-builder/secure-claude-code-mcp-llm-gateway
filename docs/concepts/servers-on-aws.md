# What moves to AWS and what stays

In the local lab every part runs on one Mac. That is easy to try, but it is not how
a company would run it: there, a laptop holds only the client pieces, and the
services that issue and check tokens live somewhere the laptop's user cannot reach
into. This page shows the lab arranged that way, with the whole server side on one
AWS host. The steps are in [`deploy/aws`](../../deploy/aws/README.md).

## The picture

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 280}}}%%
flowchart TD
    CC["Claude Code<br/><i>holds: a one-session secret</i>"]
    B["Credential broker<br/><i>holds: both tokens, the DPoP key,<br/>its own client key</i>"]
    T["SSH tunnels on the Mac<br/>127.0.0.1 ports 8080 to 8083"]
    S["The host's one open door:<br/>SSH, from the owner's address only"]
    KC["Keycloak · 8080"]
    AS["Authorization server · 8081<br/><i>holds: token signing key</i>"]
    LG["LLM gateway · 8082<br/><i>the only user that may use<br/>the host's AWS role</i>"]
    MG["MCP gateway · 8083<br/><i>holds: tool rules</i>"]
    M["Mock model · 8765"]
    TS["Mock tool server · 8767"]
    BR["Amazon Bedrock"]
    CC --> B
    B -->|"the same addresses<br/>as in the local lab"| T
    T ==>|"one encrypted connection"| S
    S --> KC
    S --> AS
    S --> LG
    S --> MG
    LG --> M
    LG -.->|"with the Bedrock backend"| BR
    MG --> TS
    classDef mac fill:#1e3a5f,stroke:#60a5fa,color:#fff
    classDef door fill:#7c2d12,stroke:#fb923c,color:#fff
    classDef host fill:#14532d,stroke:#4ade80,color:#fff
    classDef back fill:#3f3f46,stroke:#a1a1aa,color:#fff
    class CC,B,T mac
    class S door
    class KC,AS,LG,MG,M,TS host
    class BR back
```

Blue boxes are on the Mac. Green boxes are on the AWS host, each listening only on
that host's own loopback address. The orange box is the single way from one to the
other.

## Why no code had to change

Every address in the lab is fixed to `127.0.0.1`: where the broker signs in, where
it asks for tokens, which gateway address a proof is signed for, and which issuer a
gateway trusts. Those fixed addresses are part of what the checks check.

A tunnel keeps them true on both machines. On the Mac, port 8081 of `127.0.0.1` is
the tunnel's end; whatever the broker sends there comes out on the host and is
delivered to port 8081 of the host's own `127.0.0.1`, where the authorization server
listens. Neither program can tell. The broker's proof says "for
`https://127.0.0.1:8082/v1/messages`", and that is the address the gateway knows
itself by.

The tunnel carries traffic that is already protected. Each service still presents
its own certificate inside it, and the Mac still checks that certificate against
the service's own certificate authority. The tunnel adds a second layer and a single
door; it does not replace the first layer.

## Where each secret is made

Nothing private is copied between the machines, in either direction.

| Secret | Made on | Leaves that machine? |
|---|---|---|
| Token signing key | The host, by the authorization server's user | No |
| Each service's certificate key | The host, by that service's user | No. The public certificate authority file is fetched by the Mac |
| Nonce keys and the store of used proofs | The host, by each gateway's user | No |
| The broker's client key | The Mac | No. Its public half is given to the host when it is created |
| The DPoP key | The Mac, or its Secure Enclave | No |
| The SSH key for the session | The Mac | No. Its public half is given to AWS |
| The two shared secrets between a gateway and its mock | The host, by root, which gives a copy to each of the two users | No |
| The host's AWS role credentials | Handed out by AWS on the host | No, and only to the LLM gateway's user and root |

## What got better and what got worse

**Better.** The laptop no longer holds the token signing key, the sign-in service
or any gateway. The programs on it, Claude Code and the broker, can no longer reach
those keys as files on their own disk.

**Not yet better, in this lab.** The person at the Mac is also the host's
administrator: the SSH key that carries the tunnels signs in as an account that can
become root. So while a session is open, full control of the Mac is still control
of the signing key, one step removed. In a company the two would be different
people with different keys. A tunnel-only key for the Mac is on the backlog.

**Worse, for now.** On the Mac the signing key and the AWS role were on different
machines: the role was only ever on an AWS host. Here they share one host, together
with the sign-in service. Whoever becomes root on that host has all three. Two
things limit the damage: on the host each service runs as its own user and cannot
read the others' keys, and the host lives for a few hours and is then deleted, keys
and all. The planned next step is to split the identity services and the gateways
onto separate hosts
([decision 0001](../../workflow/decisions/0001-one-aws-host-reached-by-tunnels-first.md)).

**Unchanged.** The broker's client key is still a file on the laptop, and
everything is still synthetic.
