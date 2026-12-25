# Spec: two-host-stack

Consumes: [intent.md](intent.md)
Status: **approved** by the owner on 2026-12-25, with the three recommended
answers. [The trial](trial/README.md), which the owner runs, has not been run
yet; if it shows that something here does not work on AWS, the spec is changed
and the change is put to the owner

## Behavior

### One stack, two hosts

`deploy/aws/template.yaml` makes two hosts with one create command and removes
both with one delete command, as
[decision 0007](../../../decisions/0007-two-aws-hosts-joined-by-one-tunnel.md)
says:

| Host | Set up by | Holds | Made |
|---|---|---|---|
| Identity host | `host-setup.sh identity` | Keycloak, the authorization server, the token signing key | first |
| Gateway host | `host-setup.sh gateway` | the two gateways, the two mocks, the AWS role for Bedrock | second, when the identity host has finished |

Only the gateway host gets the role and the instance profile. The identity host
has none.

### How the pieces travel

1. The stack is told one private address for the gateway host, a parameter, and
   gives it to the identity host at start. The gateway host is later made with
   exactly that address.
2. The identity host sets itself up. At the end it sends the stack one message:
   success, with its two public pieces (the public half of its tunnel key and
   the authorization server's certificate authority), or failure. The place in
   the stack that waits for this message is a CloudFormation *wait condition*;
   the host needs no AWS role to send to it.
3. The stack makes the gateway host only after a success, and writes the
   message into its start-up data. It arrives as base64 made by the stack, so
   that no character in it can end a quotation in the start-up script and run as
   a command. `host-setup.sh gateway` takes the message in that form, unpacks
   it, and applies the checks it already has: one plain SSH public key, one
   certificate that signs itself, before anything is made.
4. The gateway host's set-up finishes, as today, only when one fetch of the
   public keys through the tunnel has worked. The stack is complete only then.
   A failure on either host fails the stack, which removes both.

What this does not change: only public pieces pass, only from the identity host
to the gateway host, and no private key is in a parameter, in start-up data or
in the stack. What is new, and said in the guide: the pieces pass through AWS's
control plane, so whoever holds the AWS user that makes the stack could change
them on the way. That user already makes both hosts and writes what they run
(the limitation decision 0007 lists), so this adds nothing to what it can do.
The message's address is in the identity host's start-up data, which on that
host only root can read.

### The firewall

Two security groups. The identity host accepts SSH from the laptops' addresses.
The gateway host accepts SSH from the laptops' addresses and from the identity
host's group, for the tunnel between the hosts. Nothing else is open on either.

### The laptop's side

The stack's outputs name two public addresses and two hosts. The guide for a Mac
(`deploy/aws/README.md`), for Windows (`README-windows.md`) and for a second
Mac (`second-mac.md`):

- check each host's SSH identity against its own console output, as today for
  one;
- open two tunnels, one to each host, with the same tunnel key: ports 8080 and
  8081 to the identity host, 8082 and 8083 to the gateway host;
- fetch each host's public files through its own tunnel. Both hosts serve them
  on their port 8090, so the laptop reaches the gateway host's at local port
  8091.

Everything after that is unchanged: the broker, the addresses file and Claude
Code see the same six loopback addresses. The pages that sign in to a host as
its administrator (`bedrock.md`, `maintaining.md`) name the gateway host, where
the switch to Bedrock runs.

### What stays

`host-setup.sh` with no role, and its two one-host rehearsal runs, stay in this
task (question 3).

## Scope

- `deploy/aws/template.yaml`, and `host-setup.sh` for the form the pieces
  arrive in and the message the identity host sends.
- `deploy/aws/rehearse.sh` and its checks: the two containers hand the pieces
  over in the stack's form, and that form is refused when it is damaged.
- `deploy/aws/operator-policy.json` only if the trial shows a permission is
  missing; `lab-user.md` to match.
- `tools/tests/test_deploy_template.py` and `test_operator_policy.py`: the
  template's rules for two hosts, each shown to fail when its rule is broken.
- The guide's pages named above, `docs/concepts/servers-on-aws.md` (a diagram
  of the order in which the stack makes things and what passes), the glossary
  for "wait condition", and `workflow/PRODUCT.md`.
- The trial's record, in [trial/README.md](trial/README.md).
- From the hand-over of `host-setup-by-role`: its outcome's status line is
  corrected to "merged" (done with this task's first commit).

## Non-goals

- Running the two-host stack on AWS. This task's only AWS run is the trial, with
  two bare hosts. The new guide's AWS blocks are first run in
  `two-host-live-run`, and the guide's list of last runs says so until then.
- The limitation "on AWS, one host holds everything" in `docs/limitations.md`
  and the main diagram: `two-host-live-run`, when two hosts have run.
- The placeholder `HOST-ADDRESS` on the Windows page: `windows-page-host-address`.
  This task changes the addresses around it and leaves the placeholder's form.
- Two stacks made by two AWS users, a network of the lab's own, IPv6 and real
  packages (decision 0007).
- Any change to component code or to the addresses file.

## Other requirements

- No private key, shared secret or token in a parameter, in start-up data, in
  the stack's outputs or in a log.
- The message is treated as untrusted text on the gateway host: it reaches the
  shell only as base64, and the pieces are checked for their form before use.
- `shellcheck deploy/aws/*.sh`, `uv run ruff check` and the docs check stay
  clean.

## Acceptance criteria

- [ ] The trial has been run by the owner and its result is recorded; the
      template uses only what the trial showed to work.
- [ ] The offline tests hold, and each is shown to fail when its rule is
      broken: only the gateway host has a role; the gateway host is made after
      the identity host's message and from it; the message enters the start-up
      script only as base64; no parameter or output can hold a private key;
      each security group opens port 22 only, the identity host's to the
      laptops, the gateway host's to the laptops and the identity host's group;
      every taggable resource carries the lab's tag.
- [ ] The guide's parameter block writes parameters the template accepts, for
      one laptop and for two.
- [ ] In the rehearsal the gateway container takes the pieces in the stack's
      form; a message that is not the expected form, or whose pieces fail their
      checks, is refused before anything is made. The existing checks pass.
- [ ] The blocks of the three laptop pages that need no AWS are pasted into an
      interactive shell and work; the ones that need AWS are listed as not run.
- [ ] The operator policy is unchanged, or each added permission is named with
      the refusal that showed the need.
- [ ] The rehearsal passes on this Mac and in CI's `host-rehearsal` job.
- [ ] An independent verifier pass is answered in the task's record.

## Open questions

Answered by the owner on 2026-12-25: the recommended answer to each of the
three. The trial is built on them.

1. **How do the pieces get from the identity host to the gateway host?**
   Recommended: a wait condition, as above. It needs no AWS role on the identity
   host and no new service. The alternatives give the identity host a role so
   that it can write the pieces to a store in the account (Parameter Store or
   S3) and the gateway host one to read them; the identity host has no role
   today, and that is worth keeping.
2. **How is the gateway host's private address known in advance?**
   Recommended: one fixed address in the account's default subnet, worked out
   by a command in the guide and given as a parameter. If the address is taken,
   the stack fails and removes itself. The alternative is a network of the
   lab's own inside the stack, where the address is a constant: no parameter,
   but about eight more kinds of resource and as many new permissions for the
   lab's AWS user.
3. **Does the one-host form go?** Recommended: the template makes two hosts
   only, from this task on; release 0.19.0 keeps the one-host guide as it was
   last run. `host-setup.sh` with no role and its two rehearsal runs stay until
   two hosts have run on AWS, then a backlog line asks whether to remove them.
   Until `two-host-live-run`, the guide on `main` describes something not yet
   run on AWS and says so. The alternative keeps both templates side by side
   until then, with two sets of steps on every page.

Decided without asking, because it follows from the above and is easy to undo:
the gateway host's public files are reached at local port 8091.
