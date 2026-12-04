# Plan: aws-hardening-live-run

Status: **done** (2026-12-04; see [outcome.md](outcome.md)). Written on 2026-12-03. No spec: the roadmap line says what must be
shown. The owner runs every `aws` command, so nothing is created or billed without
the owner typing it; that stands in for a separate approval.

## Who does what

- **The owner**, in the AWS console as an administrator: creates the policy
  `secure-claude-lab-host-boundary`, replaces the lab user's policy, re-activates
  the lab user's access key, and reads the bills.
- **The owner**, at the prompt: runs short scripts that Claude writes into the
  session's folder under `~/secure-claude-lab`. Each is assembled from the blocks of
  `deploy/aws/README.md`, found by their text, plus the few extra checks below.
  Each writes what it printed to a log beside it.
- **Claude**: everything without `aws` in it. The SSH side with the session's
  disposable keys, the tunnels, the health checks, the broker and the probe. The
  owner signs in to Keycloak in the browser when asked.

The host clones the public commit `main` points at. All work is done from a fresh
clone of it under the home folder, so the README that is followed is the published
one.

## The session, in order

Three stacks, all named `secure-claude-lab`, one after the other.

**Before any stack.** Who the CLI is signed in as, that no stack and no
`secure-claude-lab-` role exists, and the key pairs in `us-east-1` (to identify the
one left from 0.2.0).

**Stack 1: a template that must be refused.** The published template with the
role's boundary taken out. Expected: the role is refused, the stack rolls back, and
no role is left. It goes first because it is quick and tells us at once whether
the boundary condition works.

**Stack 2: the ordinary run, no administrator's key.** The README from step 1 to
step 6 as written.

- Watched for: a refusal of `iam:PassRole` when the instance profile is made, and of
  the firewall rule if it is added before the group's tag exists.
- The tunnel key on a live host: the five ports forward; another port, a command, a
  terminal and a port back toward the Mac are refused.
- `ec2-user` accepts no key: the tunnel key and a fresh key are both refused there.
- The broker's run through the tunnels, ending in `MOCK_TOOL_OK`.
- Tags on the launch template and the instance profile.
- Refused for the lab user: `terminate-instances` on the lab's own host, tried as a
  dry run (AWS makes the same permission decision and terminates nothing either
  way), and offering the host a key through EC2 Instance Connect.
- The allowed address: change it to a documentation address (`192.0.2.1`) with
  `update-stack`, see that port 22 no longer answers the Mac, then change it back
  with the README's command and see that it answers again. This covers both "port
  22 refuses a second address" and the untried `update-stack` command with the one
  address we have.
- Delete, and the five nothing-left checks.

**Stack 3: with an administrator's key, then Bedrock.**

- Watched for: the key pair's stored parameter when the stack is deleted.
- On the host, as its administrator: what the SSH server applies to `lab-tunnel`,
  that those settings were written before the key was, whether EC2 Instance Connect
  gives the SSH server another source of keys, and what the Systems Manager agent
  is doing.
- The switch to Bedrock and `lab_invoke.py --stop-sequence-check`. Expected: both
  lines name `stop_sequence=5`, then `stop_sequence_check_succeeded`, exit code 0.
- Delete, the nothing-left checks, and the session's files removed from the Mac.

**After.** The owner makes the access key inactive again and reads, in the billing
console, what the 0.5.0 runs and this one cost, and the November 2026 bill for the
0.2.0 run.

## If a step is refused

The error names the permission. Stop, delete what exists, change
`operator-policy.json` on this branch with its test, have the owner replace the
policy in the console, and go on. Every such change is listed in the outcome.

## Cost

Two hosts of about half an hour each at about 5 cents an hour, and a handful of
Bedrock requests of at most 128 output tokens: a few cents.

## What is written afterwards

`outcome.md` with what was seen at each step; the README's "Not yet run on AWS in
this form" and "Not yet checked on a live host" notes replaced by what was found;
the roadmap row; anything found and not fixed, filed.
