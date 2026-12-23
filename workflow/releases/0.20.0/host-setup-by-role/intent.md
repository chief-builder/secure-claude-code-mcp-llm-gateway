# Intent: host-setup-by-role

Release: 0.20.0 · Roadmap line: host-setup-by-role · Capability: Hosted identity
services

**Problem.** On AWS the lab's whole server side runs on one host, so that host
holds the token signing key, the sign-in service (Keycloak) and the AWS role that
may call Bedrock. Someone who breaks into a gateway, the code that reads requests
and model replies, is on the machine with the other two.
[Decision 0007](../../../decisions/0007-two-aws-hosts-joined-by-one-tunnel.md)
splits this into an identity host and a gateway host joined by one SSH tunnel.
The set-up script, `deploy/aws/host-setup.sh`, can only set up everything on one
machine, and the decision left one question open: how the two hosts come to trust
each other when nobody signs in to either.

**Why now.** It is the first of the three host tasks of 0.20.0 and the only one
that needs no AWS: the stack (`two-host-stack`) and the live run
(`two-host-live-run`) both build on a script that knows the two roles.

**Success looks like.** The script sets up an identity host or a gateway host,
and the rehearsal in containers runs both, joins them with the tunnel, and shows
a gateway fetching the authorization server's public keys through it — and
failing to when the tunnel is down. The trust question is settled and shown: only
public pieces pass between the hosts, in one direction.

**Constraints.** No AWS and none of the owner's credentials. No component code
changes (decision 0007). The one-host set-up keeps working, because the stack
template on `main` still calls it until `two-host-stack` ships. Key handling, so
the plan needs the owner's approval.
