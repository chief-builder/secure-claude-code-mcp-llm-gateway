# ADR-0007: Two AWS hosts, identity and gateway, joined by one SSH tunnel

Date: 2026-12-14
Status: **accepted**

**Context.** [Decision 0001](0001-one-aws-host-reached-by-tunnels-first.md) put the
whole server side on one AWS host first and promised a split second. Today that one
host holds the token signing key, the sign-in service (Keycloak) and the AWS role
that may call Bedrock, so breaking into it gives all three. Operating-system users
and a firewall rule keep the services apart on the host; a second machine does not.

Reading the code showed how little crosses between the two halves. Each gateway
fetches the authorization server's metadata and public keys from
`https://127.0.0.1:8081` (`key` in `components/gateway/gateway.py`), checks the
reply against the lab's certificate authority, and keeps the keys for a while.
Nothing else goes from one half to the other: the authorization server talks to
Keycloak, each gateway talks to the mock behind it, and the gateways' shared
replay store and nonce key are files next to them.

Three things had to be chosen before any task could be written. The owner chose
all three on 2026-12-14.

**Decision.**

1. *Two hosts.* An identity host runs Keycloak and the authorization server and
   holds the signing key. A gateway host runs both gateways and both mocks and is
   the only one with the Bedrock role. A laptop opens tunnels to both.
2. *The key fetch goes through an SSH tunnel between the hosts*, to the
   authorization server's loopback port, with a key that can forward that one
   port and nothing else. Every listener stays on loopback, the issuer stays
   `https://127.0.0.1:8081`, and no component code changes. The fetch is still
   HTTPS checked against the lab's certificate authority inside the tunnel.
3. *One CloudFormation stack makes both hosts*, with one create and one delete
   command as today.
4. *IPv6 addresses and real packages are not part of this.* No address changes,
   so the addresses file needs no IPv6; each host clones the whole repository
   and starts only its own services. Both lines stay on the backlog on their own.

**What the split protects against, and what it does not.** Someone who breaks into
a gateway process, the code that reads requests and model replies, is no longer on
the machine with the signing key or Keycloak's users. Someone who breaks into the
identity host has no Bedrock role to use. It does not protect against whoever holds
the AWS user that makes the stack: that user makes both hosts and writes what they
run. This is listed as a limitation.

**Alternatives considered.**

- The authorization server listening on its private network address with TLS:
  closer to a company, but it ends the rule that every listener is on loopback, and
  the issuer's name must then be one that a laptop and the gateway both resolve.
  That means a hosts-file entry on every laptop or a change to accepted
  token-validation code, to separate "who issued this" from "where to fetch keys".
- The laptop's own tunnels carrying the fetch from one host to the other: no link
  between the hosts at all, but the gateways work only while a laptop is connected
  and two laptops compete for one port.
- Two stacks made by two AWS users, as two teams would: answers the limitation
  above, and doubles the AWS commands the owner runs by hand and the policies to
  keep.
- Staying on one host for good: no work, and leaves what decision 0001 called
  accepted "only until the second slice".
- A third host for the MCP gateway: nothing it holds needs keeping from the
  model gateway.

**Consequences.**

- Two hosts cost about twice as much per run and take two sets of tunnels; the
  laptop's instructions, on Mac and Windows, name two addresses.
- The host set-up script takes a role (identity or gateway), and the rehearsal in
  containers runs both roles with the tunnel between them, so most of this is
  proven without AWS.
- Open, for the build task's plan, which needs approval because it handles keys:
  how the hosts come to trust each other when nobody signs in to either. The
  gateway host needs the identity host's certificate authority (public), and one
  host needs the other's SSH public key. No private key may pass through a
  template parameter or the instance's start-up data. The direction to try first:
  the identity host is made first, makes its own SSH key, and hands its public
  pieces to the stack; the gateway host is made second, accepts that key for
  listening on loopback port 8081 only, and the identity host dials out. Every
  public piece then flows one way, and the gateway host holds nothing that opens
  the identity host. Whether a stack can carry those pieces this way has not been
  tried on AWS.
- A gateway whose tunnel is down answers `trust_unavailable` once its kept keys
  run out, as it does today when the authorization server is down. The tunnel is
  a service that restarts itself.
