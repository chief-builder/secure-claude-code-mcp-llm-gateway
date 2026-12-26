# What moves to AWS and what stays

In the local lab every part runs on one Mac. That is easy to try, but it is not how
a company would run it: there, a laptop holds only the client pieces, and the
services that issue and check tokens live somewhere the laptop's user cannot reach
into. This page shows the lab arranged that way, with the whole server side on
AWS. The steps are in [`deploy/aws`](../../deploy/aws/README.md).

> Since release 0.20.0 those steps make two AWS hosts, not one:
> [two hosts, joined by one tunnel](#two-hosts-joined-by-one-tunnel), at the end
> of this page. Two hosts have not run on AWS yet. Until they have, the picture
> below and the sections after it show the one host that every run so far
> used, and that release 0.19.0's steps make.

## The picture

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 280}}}%%
flowchart TD
    CC["Claude Code<br/><i>holds: a one-session secret</i>"]
    B["Credential broker<br/><i>holds: both tokens, the DPoP key,<br/>its own client key</i>"]
    T["SSH tunnels on the Mac<br/><i>holds: a key that can only<br/>forward five loopback ports</i>"]
    S["The host's one open door:<br/>SSH, from the owner's address<br/>(and a second laptop's, if one was named),<br/>as a user with no shell"]
    KC["Keycloak · 8080"]
    AS["Authorization server · 8081<br/><i>holds: token signing key</i>"]
    LG["Model gateway · 8082<br/><i>the only user that may use<br/>the host's AWS role</i>"]
    MG["MCP gateway · 8083<br/><i>holds: tool rules</i>"]
    M["Mock model · 8765"]
    TS["Mock tool server · 8767"]
    PF["Public files · 8090<br/><i>the certificates the laptop<br/>needs to trust the services</i>"]
    BR["Amazon Bedrock"]
    CC --> B
    B -->|"the same addresses<br/>as in the local lab"| T
    T ==>|"one encrypted connection"| S
    S --> KC
    S --> AS
    S --> LG
    S --> MG
    S --> PF
    LG --> M
    LG -.->|"with the Bedrock backend"| BR
    MG --> TS
    classDef mac fill:#1e3a5f,stroke:#60a5fa,color:#fff
    classDef door fill:#7c2d12,stroke:#fb923c,color:#fff
    classDef host fill:#14532d,stroke:#4ade80,color:#fff
    classDef back fill:#3f3f46,stroke:#a1a1aa,color:#fff
    class CC,B,T mac
    class S door
    class KC,AS,LG,MG,M,TS,PF host
    class BR back
```

[The whole lab in one picture](the-whole-lab.md) shows the same parts without
AWS, with a table of who holds what. Blue boxes are on the Mac. Green boxes are on the AWS host, each listening only on
that host's own loopback address. The orange box is the single way from one to the
other. GitHub's tool server is not part of this picture: the host's MCP gateway
is set up with the mock tool server alone.

## Why no code had to change

Every address in this arrangement is on `127.0.0.1`, the lab's usual six: where the broker signs in, where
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

## A second Mac

A second Mac can use the same host at the same time. It brings three public
values of its own, given to the host when it is created: its address, its tunnel
key and its client key.

```mermaid
flowchart LR
    subgraph M1["The owner's Mac"]
        B1["Broker, signed in as<br/>synthetic-employee"]
    end
    subgraph M2["A second Mac"]
        B2["Broker, signed in as<br/>synthetic-analyst"]
    end
    subgraph H["The AWS host"]
        F["Firewall: SSH from<br/>the two named addresses"]
        T["lab-tunnel: two keys,<br/>the same limits on each"]
        S["The services, on loopback.<br/>The authorization server holds<br/>both Macs' client keys"]
        F --> T --> S
    end
    B1 -->|"its own tunnel key"| F
    B2 -->|"its own tunnel key"| F
    classDef one fill:#1e3a8a,stroke:#60a5fa,color:#fff
    classDef two fill:#14532d,stroke:#4ade80,color:#fff
    classDef host fill:#3f3f46,stroke:#a1a1aa,color:#fff
    class B1 one
    class B2 two
    class F,T,S host
```

Each Mac makes its own keys and keeps the private halves. The second Mac needs no
AWS access: its person sends the owner three public values, and gets back the
host's address and the fingerprint to check it by.

A key belongs to a Mac, not to a person. Neither the tunnel key nor the client
key says who is signed in, so either Mac's keys work for either user. What is
personal is the token: it carries the identity of whoever signed in to Keycloak,
and it works only with the key of the broker it was issued to.
[Two users, one set of services](two-users.md) shows that part. The steps are in
[`deploy/aws`](../../deploy/aws/second-mac.md). This arrangement is held
by the rehearsal and was run on AWS with two Macs on 2026-12-06
([record](../../workflow/releases/0.7.0/two-mac-live-run/outcome.md)).

## Where each secret is made

Nothing private is copied between the machines, in either direction.

| Secret | Made on | Leaves that machine? |
|---|---|---|
| Token signing key | The host, by the authorization server's user | No |
| Each service's certificate key | The host, by that service's user | No. The public certificate authority file is fetched by the Mac |
| Nonce keys and the store of used proofs | The host, by each gateway's user | No |
| The broker's client key | The Mac | No. Its public half is given to the host when it is created |
| The DPoP key | The Mac, or its Secure Enclave | No |
| The SSH key for the tunnels | The Mac | No. Its public half is given to the host, for a user that can only forward five ports |
| An administrator's SSH key | Nowhere, unless the owner asks for one | Its public half is given to AWS only then |
| The two shared secrets between a gateway and its mock | The host, by root, which gives a copy to each of the two users | No |
| The host's AWS role credentials | Handed out by AWS on the host | No, and only to the model gateway's user and root |

## What got better and what got worse

**Better.** The laptop no longer holds the token signing key, the sign-in service
or any gateway. The programs on it, Claude Code and the broker, can no longer reach
those keys as files on their own disk.

Someone with full control of the Mac can use the session that is open, as before,
but cannot mint tokens or change who may have which tool. The SSH key on the Mac
signs in as a user with no shell and can only forward five loopback ports, and by
default no key at all signs in as the host's administrator. This was not so in the
first version of the AWS host, where one key did both.

**Still true.** Whoever can act in the AWS account can reach the host by other
means, and the lab's AWS profile is on the Mac while a session is prepared: with
it the host could be replaced by another, though the first host's keys would be
gone, not handed over. And if the owner asks for an administrator's key, to look at the host or to
switch it to Bedrock, whoever holds that key controls the host.

**Narrower since 0.6.0: what the lab's AWS profile can do.** That profile must be
able to create the host's role, and a user who can create roles can usually give
themselves anything. Two limits stop that here.

```mermaid
flowchart TD
    KEY["Lab user's access key<br/><i>on the Mac while a session is prepared</i>"]
    CFN["CloudFormation<br/>one stack name: secure-claude-lab"]
    EC2["Host, firewall rule, launch settings<br/><i>two instance sizes only</i>"]
    ROLE["Host's role<br/><i>its own policy: one named model</i>"]
    CEIL["Ceiling on the role<br/><i>Bedrock model calls, nothing else</i>"]
    ADMIN["Administrator, once, in the console"]
    OTHER["Anything else in the account"]
    KEY -->|"may create, change, delete"| CFN
    CFN -->|"changes EC2 on the user's behalf"| EC2
    CFN -->|"creates a role only<br/>if it carries the ceiling"| ROLE
    CEIL -.->|"limits, whatever the policy says"| ROLE
    ADMIN -.->|"creates; the lab user cannot edit it"| CEIL
    KEY -.-x|"direct EC2 changes refused"| EC2
    CFN -.-x|"cannot delete it, or add<br/>a firewall rule to it"| OTHER
    CFN -.->|"can still place a host<br/>in its networks"| OTHER
    classDef limit fill:#fff3e0,stroke:#e65100,color:#000
    class CEIL,CFN limit
```

The ceiling is a [permissions boundary](../glossary.md#permissions-boundary): a
second policy on the role that the role's own policy cannot exceed. The lab's user
may create a role, or write its policy, only when the role carries it, and has no
permission to change it. Its EC2 permissions that change something work only when CloudFormation
makes the call for the lab's one stack, and a firewall rule can be added only to
a security group tagged for the lab.

It is narrower, not safe. CloudFormation acts for whoever wrote the template, so
someone with the key could still run hosts of their own design in the account's
existing networks, call Bedrock models at the owner's expense, and leave behind
a role, limited to Bedrock, that trusts someone else and outlives the key. The
refusals were seen on AWS on 2026-12-04
([record](../../workflow/releases/0.6.0/aws-hardening-live-run/outcome.md)).

**Worse, for now.** On the Mac the signing key and the AWS role were on different
machines: the role was only ever on an AWS host. Here they share one host, together
with the sign-in service. Whoever becomes root on that host has all three. Two
things limit the damage: on the host each service runs as its own user and cannot
read the others' keys, and the host lives for a few hours and is then deleted, keys
and all. The next step is to split the identity services and the gateways onto
separate hosts
([decision 0007](../../workflow/decisions/0007-two-aws-hosts-joined-by-one-tunnel.md)).
Since 0.20.0 the set-up script and the stack do that;
[the next section](#two-hosts-joined-by-one-tunnel) shows how. It has not run on
AWS yet.

**Unchanged.** The broker's client key is still a file on the laptop, and
everything is still synthetic.

## Two hosts, joined by one tunnel

This is what the steps in `deploy/aws` make since release 0.20.0. The two hosts'
set-up is rehearsed together in containers, and the way the stack hands one
host's public pieces to the other was tried on AWS with two bare hosts on
2026-12-26
([record](../../workflow/releases/0.20.0/two-host-stack/trial/README.md#result)).
The lab itself has not run on two AWS hosts yet.

The identity host keeps Keycloak, the authorization server and the token signing
key. The gateway host keeps the two gateways, the two mocks and the AWS role.
Someone who breaks into a gateway is then no longer on the machine with the
signing key, and someone who breaks into the identity host finds no AWS role.

The gateways need one thing from the other host: the authorization server's
public keys, to check a token's signature. They fetch them from
`https://127.0.0.1:8081`, as they always have. A tunnel between the hosts puts
the authorization server's port at that address on the gateway host.

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 260}}}%%
flowchart LR
    subgraph ID["Identity host, made first"]
        KC["Keycloak · 8080"]
        AS["Authorization server · 8081<br/><i>holds: token signing key</i>"]
        LK["lab-link<br/><i>holds: an SSH key it made itself;<br/>the private half never leaves</i>"]
    end
    subgraph GW["Gateway host, made second"]
        SSH["SSH server<br/><i>accepts the link key for one thing:<br/>a listener on its loopback port 8081</i>"]
        P["127.0.0.1:8081<br/>on this host"]
        LG["Model gateway · 8082<br/><i>may use the AWS role</i>"]
        MG["MCP gateway · 8083"]
    end
    LK ==>|"dials out, and dials again<br/>whenever the connection ends"| SSH
    SSH --- P
    LG -->|"fetches the public keys,<br/>checks the certificate"| P
    MG -->|"the same"| P
    P -.->|"through the tunnel"| AS
    AS --> KC
    classDef identity fill:#1e3a5f,stroke:#60a5fa,color:#fff
    classDef gateway fill:#14532d,stroke:#4ade80,color:#fff
    classDef door fill:#7c2d12,stroke:#fb923c,color:#fff
    class KC,AS,LK identity
    class LG,MG,P gateway
    class SSH door
```

Nobody signs in to either host, so each is given what it needs when it is made.
Only public pieces pass between them, and only one way. The stack carries them:
it makes the identity host, waits for one message from it, and makes the
gateway host from that message.

```mermaid
sequenceDiagram
    participant O as The owner's Mac
    participant S as The stack (CloudFormation)
    participant I as Identity host
    participant G as Gateway host
    O->>S: create, with one private address<br/>chosen for the gateway host
    S->>I: make it, with that address and a web address<br/>to send one message to
    I->>I: set-up: lab-link makes an SSH key pair,<br/>the services start
    I-->>S: one message: the link key's public half and the certificate<br/>authority for the authorization server. Or: set-up failed
    Note over S: a failure, or 20 minutes of silence,<br/>and the stack removes everything
    S->>G: make it, at the chosen address, with the message<br/>as base64 in its start-up data
    G->>G: hold the message to its form, then each piece to its own
    G->>G: accept the link key for a listener on 127.0.0.1:8081, nothing else
    I->>G: dial out with the link key (it has been trying since it started)
    Note over I,G: first contact: the identity host records<br/>the gateway host's SSH key
    G->>I: a gateway fetches the public keys through the tunnel,<br/>and checks the certificate against the piece it was given
    Note over G: the gateway host is ready only after one fetch has worked
    G-->>S: ready
    S-->>O: stack complete
```

The place in the stack that waits for the identity host's message is a
[wait condition](../glossary.md#wait-condition). Sending to it needs no AWS
role, so the identity host still has none. The message is text from another
machine that ends up in a script run by root, so the stack hands it over as
base64: letters, digits and three signs, none of which can end a quotation and
start a command. The gateway host decodes it and refuses anything but one name
with two pieces of plain text, before it makes anything.

A laptop now opens two tunnels with its one key, one to each host. Each host
lets that key reach its own services only.

What the tunnel's key can do is held in two places on the gateway host, on the
key and in the SSH server's settings, as for a laptop's key. The rehearsal
removes each in turn and shows the other still refuses everything but the one
listener, with one exception it also shows: the key's options alone do not stop
its holder making a socket file on the gateway host, which nothing listens for.
The server's settings do.

| | Identity host | Gateway host |
|---|---|---|
| Runs | Keycloak, the authorization server | The two gateways, the two mocks |
| Holds | The token signing key, each laptop's public client key, the link's private key | The nonce keys, the stores of used proofs, the tool rules |
| AWS role | None. The address that would hand one out is kept to root | The model gateway's user, and root |
| A laptop's tunnel key reaches | Ports 8080, 8081 and 8090 | Ports 8082, 8083 and 8090 |
| Holds of the other host | Its SSH public key, recorded at first contact | Two public pieces. Nothing that opens the identity host |

If the tunnel is down, the gateways go on with the keys they fetched for up to a
minute. After that they refuse every request with "trust unavailable", as they do
today when the authorization server is down, until the tunnel is back.

Two limits. The pieces pass through AWS, so the AWS user that makes the stack
could put others in their place; that user already makes both hosts and writes
what they run. And the identity host cannot be told the gateway host's SSH key in advance,
because it is made first. It accepts the key it meets at first contact and refuses
any other afterwards. A machine that got in first at that address would be offered
the authorization server's port, which gives tokens only to a registered client
key together with a sign-in. It would not get a key or a token.
