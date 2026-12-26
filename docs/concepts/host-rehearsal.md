# The hosts' set-up, rehearsed without AWS

The lab's AWS hosts set themselves up at first start, from one script, with
nobody signed in to watch. A mistake in that script can leave a private key
readable, a port open, or a laptop's key able to do more than forward. Finding
that out on AWS costs a host, an hour and the owner's own AWS commands.

So the script is rehearsed first, in containers on the machine where the change
is made, and again on every pull request. This page shows what the rehearsal
runs, how it knows a refusal is real, and what it cannot tell you. To run it,
see [changing the host scripts](../../deploy/aws/maintaining.md).

## What it runs

`bash deploy/aws/rehearse.sh` makes three runs, each in fresh Amazon Linux 2023
containers, the system the hosts use.

```mermaid
flowchart TD
    T["The files git tracks,<br/>as they are in the working folder"]
    R1["Run 1 · one host, one Mac<br/><i>every generated file must be<br/>exactly its expected copy</i>"]
    R2["Run 2 · one host, two Macs<br/><i>a second laptop's keys, with<br/>the same limits on each</i>"]
    R3I["Run 3 · the identity host<br/><i>Keycloak's place, the authorization<br/>server, the signing key</i>"]
    R3G["Run 3 · the gateway host<br/><i>the two gateways, the two mocks</i>"]
    R3T["Run 3 · the two together<br/><i>the tunnel up, down, up again,<br/>and an impostor</i>"]
    T --> R1
    T --> R2
    T --> R3I
    R3I -->|"one message with<br/>two public pieces"| R3G
    R3G --> R3T
    classDef one fill:#1e3a5f,stroke:#60a5fa,color:#fff
    classDef two fill:#14532d,stroke:#4ade80,color:#fff
    class R1,R2 one
    class R3I,R3G,R3T two
```

In each container the set-up script runs as root, as on a host, up to the point
where a real host is needed: it installs the software, makes the users, the keys
and the settings, and writes the service units. It does not start anything. The
checks then start the services themselves, from the commands in the units, and
look at what the script left.

Runs 1 and 2 are everything on one host, which is what the steps in
[`deploy/aws`](../../deploy/aws/README.md) make today. Run 3 is the two hosts of
[decision 0007](../../workflow/decisions/0007-two-aws-hosts-joined-by-one-tunnel.md),
on a Docker network of their own, made in the order a stack will make them.
[What moves to AWS and what stays](servers-on-aws.md#two-hosts-joined-by-one-tunnel)
explains that arrangement.

## How it knows a refusal is real

A check that says "this was refused" proves little by itself: a probe that is
broken is refused too. The rehearsal uses three habits to make a refusal mean
something.

**A control with the limit taken away.** A laptop's tunnel key, and the key for
the tunnel between the hosts, are each limited in two places: on the key, and in
the SSH server's settings. The probes run against a real SSH server four times.

```mermaid
flowchart LR
    A["Both limits"] --> B["Neither limit,<br/>and a shell"]
    B --> C["The key's options alone,<br/>and a shell"]
    C --> D["The server's settings alone,<br/>and a shell"]
    A -.- A1["everything but the one<br/>allowed thing is refused"]
    B -.- B1["the same probes<br/>get through"]
    C -.- C1["refused again"]
    D -.- D1["refused again"]
    classDef good fill:#14532d,stroke:#4ade80,color:#fff
    classDef open fill:#7c2d12,stroke:#fb923c,color:#fff
    class A,C,D good
    class B open
```

The second column is the control: with neither limit the probes succeed, so they
can tell open from closed. The third and fourth show that either limit alone
is enough, with the shell given back so that the missing shell is not what
refuses.

**"Nothing was made" after a group of refusals.** A bad input must stop the
script before it makes anything. The script failing is not enough, because it
also fails when it did the wrong thing first and stumbled later. After each
group of bad inputs the rehearsal looks for a user, a folder or an installed
environment, and there must be none. This caught a real fault while the two
roles were built: a hollow certificate got past a first check and was refused
only after everything had been installed. The independent review then found
more of the kind, a certificate request and a public key given a certificate's
label. The script now asks that the certificate authority vouches for itself,
before it makes anything, and the rehearsal gives it each of those.

**Whole files, not lines.** Each generated unit, SSH setting and key option is
compared with a copy in `deploy/aws/expected/`. A change to a command line or a
protection shows up as a difference in review, in the same commit.

## The two hosts together

The third run ends with the checks that need both containers. The tunnel is
started from the command in the identity host's unit, and a made-up token is
sent to each gateway. A gateway reads the token's key ID and asks the
authorization server for that key before it looks at anything else, so its
answer shows whether the keys could be fetched.

```mermaid
sequenceDiagram
    participant I as Identity container
    participant G as Gateway container
    Note over G: no tunnel yet
    G->>G: made-up token → 503, trust_unavailable
    I->>G: the tunnel, from the unit's command
    Note over I: records the gateway's SSH key
    G->>I: each gateway fetches the keys through the tunnel
    G->>G: made-up token → 401, not a valid token
    I--xG: tunnel stopped
    Note over G: 65 seconds: the keys the gateways kept run out
    G->>G: made-up token → 503, trust_unavailable
    I->>G: the tunnel again
    G->>G: made-up token → 401
    Note over G: the SSH server is given a new key,<br/>as another machine at this address would have
    I->>G: control: told to forget the recorded key,<br/>the same command gets through
    I--xG: with the recorded key, the tunnel is refused,<br/>and nothing listens
```

Before any of that, the rehearsal looks on the gateway container for the
identity container's five secrets, by checksum, and must find none. The same
search is then pointed at one of the gateway container's own secrets and must
find it.

On a host, Keycloak runs in Docker, and the rehearsal's containers have no Docker
of their own. The authorization server asks Keycloak two questions as it starts:
its description and its public keys. A stand-in answers those two, under the certificate the
set-up made for Keycloak, so the real authorization server starts from its
unit's command.

## Is each check able to fail?

A passing check shows the script is right, not that the check would notice if it
were wrong. When the two roles were added, each new check in the set-up script
was weakened on purpose, one at a time, and the rehearsal was run to see a check
fail. The table of what was weakened and what caught it is in
[the task's record](../../workflow/releases/0.20.0/host-setup-by-role/outcome.md).

## What a passing rehearsal does not tell you

- **Nothing about AWS.** The stack, its firewall rules, the AWS role really being
  refused to other users, and Bedrock are proven only by a live run.
- **Nothing about `systemd`.** The units are compared and their commands are
  run by hand. That `systemd` starts them, and starts the tunnel again when it
  ends, is not shown.
- **Nothing about Keycloak itself.** A stand-in answers for it.
- **The parts of the script a container cannot run are read as text**, for a few
  fixed lines: the order in which the firewall rule and Keycloak start, for one.
  That is weaker than running them.
- **How the two public pieces travel on AWS.** The rehearsal builds the identity
  host's message with the same line the stack's template has, and hands it to
  the gateway container in the form the stack uses. The stack itself carrying
  it was tried on AWS on 2026-12-26 with two bare hosts
  ([record](../../workflow/releases/0.20.0/two-host-stack/trial/README.md#result)),
  not yet with the lab's own.
