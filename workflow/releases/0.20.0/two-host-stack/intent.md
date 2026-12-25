# Intent: two-host-stack

Release: 0.20.0 · Roadmap line: two-host-stack · Capability: Hosted identity
services

**Problem.** The set-up script can now set up an identity host or a gateway host
([host-setup-by-role](../host-setup-by-role/outcome.md)), and the rehearsal runs
the two together in containers. Nothing on AWS uses it: the CloudFormation
template still makes one host that holds the token signing key, the sign-in
service (Keycloak) and the AWS role for Bedrock together, and the laptop's pages
for Mac and Windows name one address.
[Decision 0007](../../../decisions/0007-two-aws-hosts-joined-by-one-tunnel.md)
says one stack makes both hosts, the identity host first, and carries its two
public pieces (an SSH public key and a certificate authority) to the gateway
host. Whether a stack can do that has never been tried on AWS.

**Why now.** It is the third task of 0.20.0 and the two after it wait for it:
`windows-page-host-address` edits the addresses this task changes, and
`two-host-live-run` runs what this task writes.

**Success looks like.** One create command makes two hosts that set themselves up
and find each other with nobody signed in to either, and one delete command
removes both. A reader of the guide, on a Mac or on Windows, opens tunnels to two
addresses and runs Claude Code as before. The way the pieces travel is one that
was seen to work on AWS, in a small trial, before the template was written
around it.

**Constraints.** The owner runs every `aws` command; this task runs none. No
private key passes through a template parameter, a host's start-up data or the
stack (decision 0007). No component code changes. The lab's AWS user stays as
narrow as it is: a new permission is added only if the trial shows it is needed.
The hand-over of trust between the hosts is key handling, so the plan needs the
owner's approval.
