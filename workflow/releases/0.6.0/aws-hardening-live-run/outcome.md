# Outcome: aws-hardening-live-run

Consumes: [plan.md](plan.md)
Date: 2026-12-04 (times in this record are UTC; it was the evening of 3 December
where the owner sat)

## The answer

The three things 0.6.0 built for the AWS host work on AWS: the tunnel-only SSH key,
the lab user's narrower permissions with the ceiling on its role, and the name of
the matched stop sequence in a streamed Bedrock reply. The run found one fault in
the new permissions, which was fixed and proven in the same session, and four
smaller things, written into the README or filed.

Everything was in `us-east-1`, from the public commit `f2504dd`, with the lab's
AWS user. The owner ran every `aws` command, from scripts assembled from the
README's blocks by their text. Claude ran the SSH side with the session's
disposable keys. Four stacks were made, one after another, all named
`secure-claude-lab`; two of them became hosts, each alive for under half an hour.

## The fault that was found and fixed

**A stack whose role was refused could not roll back.** The first stack used the
template with the role's ceiling taken out, to see it refused. AWS refused
`iam:CreateRole`, as intended, and no role was made. CloudFormation then rolled
back, and as part of that asked to remove the policy of the role that was never
made. The lab user was allowed `iam:DeleteRolePolicy` only on a role carrying the
ceiling; a role that does not exist carries none; so that was refused too. The
stack ended in `ROLLBACK_FAILED`, then `DELETE_FAILED`, holding the stack's name.

An ordinary reader would have met it as well: anyone whose role fails to be
created, for example by skipping the step that creates the ceiling policy.

- *Cleared* with `delete-stack --retain-resources Role`, which the lab user may
  do. Nothing real was left.
- *Fixed* in `deploy/aws/operator-policy.json`: `iam:DeleteRolePolicy` moved to
  the statement without the ceiling condition. For a role under the ceiling
  nothing changes. What the key's holder gains: it can remove the policies of, and
  then delete, a role named `secure-claude-lab-` that has no ceiling. It cannot
  make such a role, so that means one an administrator made under the lab's name,
  or one left by the 0.5.0 version of the procedure. The policy test now fails if
  the condition comes back or the permission goes. This
  departs from the spec of `operator-permissions-boundary`, which put the
  condition on all three actions.
- *Proven*: the owner replaced the policy in the console and ran the same stack
  again. The role was refused, the stack reached `ROLLBACK_COMPLETE`, was deleted,
  and no role was left.
- The README's warning for an existing lab user, that the new permissions cannot
  remove a role without a ceiling, is no longer true and was taken out.

## What was seen

### The lab user's permissions

| Check | Result |
|---|---|
| A stack whose role has no ceiling | Refused at `iam:CreateRole`; no role made (twice) |
| The ordinary stack, no administrator's key | Created at the first attempt, no failed event |
| A stack with an administrator's key | Created at the first attempt; key pair `secure-claude-lab-admin` made |
| Handing the role to EC2 when the instance profile is made (watched for) | Not refused |
| The firewall rule on the newly tagged group (watched for) | Not refused |
| The key pair's stored parameter when its stack is deleted (watched for) | Not refused; no key pair left |
| The role on the live stack | Carries `secure-claude-lab-host-boundary` and the tag `project` |
| `terminate-instances` on the lab's own host, directly | Refused (`UnauthorizedOperation`). Tried as a dry run: the same permission decision, and nothing is terminated whichever way it goes |
| Offering the host a key through EC2 Instance Connect | Refused (`AccessDeniedException`) |
| Deleting each stack, and the five nothing-left checks | Clean both times; all five empty |

### The tunnel-only key, on the first host

The five ports forwarded: the four health checks passed, and the four certificate
files and the marker came from port 8090. With the same key:

| Tried | Result |
|---|---|
| Forward to the SSH server's own port, 22 | `administratively prohibited` |
| Forward to another loopback port, 8765 (the mock model) | `administratively prohibited` |
| A command (`id`) | Not run: `This account is currently not available.` |
| A terminal | `PTY allocation request failed` |
| A port back toward the Mac | `remote port forwarding failed` |
| Sign in as `ec2-user` or `root` | `Permission denied`, with the tunnel key and with a fresh key |
| Sign in as `lab-tunnel` with a key it was not given | `Permission denied` |

A second connection forwarding to an allowed port, made the same way as the
refused ones, worked, so the refusals mean something. `ec2-user` accepting no key
is shown from outside only: with no administrator's key nobody can look inside,
which is the point.

The broker's run through the tunnels, after the owner signed in to Keycloak, ended
with `MCP tools: mcp__lab__lab_echo` and `MOCK_TOOL_OK`.

### The allowed address, on the first host

- `update-stack` changed the allowed address to `192.0.2.1/32`, an address that
  belongs to nobody. A new connection from the Mac to port 22 then timed out.
- **The tunnel that was already open kept working.** AWS's firewall decides who may
  open a connection and does not cut one that is open. Now said in the README.
- The README's own `update-stack` command put the Mac's address back, and port 22
  answered again. That command had not been tried before.

No second real address was available; the made-up one stands in for it.

### Inside the second host, as its administrator

- **The limits are in force before the key is.** The SSH server's settings file
  for `lab-tunnel` was written at 02:40:49.68 and the key file at 02:40:49.79. The
  server reports, for that user: forwarding to the five ports only, no listening,
  no terminal, no agent, socket or X11 forwarding, and `nologin` as the forced
  command.
- **EC2 Instance Connect is installed and cannot work.** The SSH server asks its
  program for keys for every user. The program runs as a user of its own, and the
  host's firewall rule refuses that user the metadata address, so it fetches
  nothing: run by hand, it failed to connect. This was not designed; the rule was
  written to keep the role's credentials to the gateway.
- **The Systems Manager agent runs and has registered nowhere.** Its log says it
  found no credentials it may use. The host's role allows it nothing.
- **Who reaches the role.** A request for a metadata token was refused for six
  service users and answered for the gateway's.
- `ec2-user` accepts one key, the administrator's. Six services listen on
  `127.0.0.1`; only the SSH server listens on every address.

### Bedrock, on the second host

`use-bedrock.sh` ended with `the gateway is up with the Bedrock backend`. Then,
after the owner signed in:

```text
plain: stop_reason=stop_sequence stop_sequence=5 text_ends_before_it=True
streamed: stop_reason=stop_sequence stop_sequence=5 text_ends_before_it=True
stop_sequence_check_succeeded
```

Exit code 0. The gateway's log on the host held two `invocation_succeeded` events.
Two Bedrock requests were made in all, with Claude Haiku 4.5 through the `us.`
inference profile.

## Smaller findings

1. **The launch template and the instance profile carry no tags.** The stack's
   tags do not reach them. Both go with the stack, and none of the nothing-left
   checks looks for them by tag. Filed on the roadmap's backlog.
2. **Instance Connect and the Systems Manager agent are left installed.** They
   have no effect only because of the firewall rule and the role. Said in the
   README; removing them is filed on the backlog, as it changes the host script
   and needs a live run.
3. **The first read of the fingerprint can be incomplete.** On both hosts the
   console output at first held only the first line of the key's picture and no
   `SHA256:` line; a minute later it was there, and it matched what the host
   answered. The README's sentence about this now says what to look for.
4. **The one key pair in `us-east-1`** is `fots_ec2`, made on 2025-03-03 for
   another project of the owner's. It is not the lab's: the 0.2.0 run left none.

## What was not done

- **The bills.** What AWS charged for the 0.5.0 runs and for this one, and the
  November 2026 bill for the 0.2.0 run, are the owner's to read in the billing
  console; this run's charges appear there a day later. Expected for this run: a
  few cents. Recorded here when read: *not yet*.
- **A second real address** for port 22, and an administrator of the account
  using Instance Connect. Neither was available to the lab user.
- **`--secure-signer`** was not used; the software signer was. Nothing about the
  signer changed in 0.6.0.

## The verifier's pass

An independent verifier agent, with no AWS access, read the branch. It ran the
policy test, the documentation check and the linter, and tried fifteen weakened
policies against the test; all were reported. Its findings:

1. *"Every step on this page" said more than this record holds.* The README's note
   now lists what was run and what was not.
2. *"Removing a role's policy only takes power away" is not true in general:* a
   policy can hold a refusal, and a role with a policy could not be deleted
   before. Reworded here, in the test and in the pitfall, with what the key's
   holder really gains.
3. *The concept page said the lab's user may "edit" a role only under the
   ceiling.* Corrected.
4. *The bills were owed with no line on the roadmap.* Filed on the backlog.
5. *The test did not hold the fix.* It now fails if the condition is put back on
   `iam:DeleteRolePolicy`, on its statement, or the permission is removed; all
   three were tried.
6. *The agent's lack of effect rests on the role alone, and an administrator
   could switch Systems Manager on for the account.* The README says so, and that
   nobody with the permission tried Instance Connect.

## What was run offline

On the final branch: `tools` 154 passed (the policy test with its broken
variants); lint and the documentation check clean. No file under `components/`
and no host script changed in this task, so the other suites and the rehearsal
were not rerun.

## Afterwards

Both stacks are deleted and the five checks were empty after each. The session's
keys and the test clone are removed from the Mac. The owner makes the lab user's
access key inactive again.
