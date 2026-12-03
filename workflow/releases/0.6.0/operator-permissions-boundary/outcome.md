# Outcome: operator-permissions-boundary

Consumes: [spec.md](spec.md) · Recorded 2026-12-03

## What was built

- `deploy/aws/host-boundary.json`: a ceiling (permissions boundary) for the host's
  role. It allows the two Bedrock invoke actions on Bedrock models and inference
  profiles, and nothing else. An administrator creates it once by hand.
- `deploy/aws/operator-policy.json`, the lab AWS user's permissions, narrowed:
  - creating a role, and writing or removing its policy, only when the role
    carries the ceiling;
  - handing a role to EC2 only;
  - every EC2 change only when CloudFormation makes the call;
  - a firewall rule only on a security group tagged `project=secure-claude-lab`;
  - a refusal of any instance size but `t3.medium` and `t3.large`;
  - the key pair's two stored-parameter permissions only through CloudFormation.
- `deploy/aws/template.yaml`: the role carries the ceiling.
- `tools/tests/test_operator_policy.py`: the rules, with 64 broken variants.
- The procedure, the concept page with a new diagram, the glossary and the Known
  limitations entry.

No action the user had on `main` was removed; they were regrouped and conditioned.

## What is and is not proven

**Offline, run:** the tools suite, 151 passed; lint; the docs check; the host
rehearsal (`REHEARSAL PASSED`). No component code changed, so the component suites
were not rerun.

**Not proven: that AWS accepts the procedure under these permissions.** Nothing ran
against AWS. Only AWS evaluates a policy, and the proof is the task
`aws-hardening-live-run`. Its roadmap line lists the owner's two console steps,
what the new policy should be seen to refuse, and three refusals to watch for first.

**Not done:** a lint of the two files with the open-source `parliament` checker.
The download was refused by the session's permission rules.

## The checks were shown to be tested

Each rule in the test's `problems()` was switched off in turn and the test run.
Every one made at least one variant fail, after one repair:

| Rule switched off | Variants that then failed |
|---|---|
| A statement uses only the plain five fields | 2 |
| The one refusal (instance sizes) is present and unchanged | 4 |
| An action is a pattern | 0 at first; 3 after three variants were added |
| Role creation and policy writing need the ceiling | 5 (3 with only the condition half off) |
| A role is handed to EC2 only | 2 |
| IAM actions reach only the lab's roles and profiles | 2 |
| EC2 changes go through the stack | 5, then 4 after the rule was split |
| A firewall rule only on the lab's tagged group | 9 |
| No EC2 action beyond the listed ones | 4 |
| CloudFormation actions reach one stack name | 1 |
| The key pair's permissions keep their path, and (later) their condition | 1 each |
| No other service | 1 |
| No IAM, CloudFormation or Systems Manager action beyond the listed ones | 6, 2, 2 |
| The policy fits AWS's size limit | 1 |
| The ceiling file is exactly the Bedrock statement | 4 |
| The role carries the ceiling | 2 |
| The role's own policy is inside the ceiling | 1 |

## The verifier's findings, answered

An independent verifier reviewed the branch, reasoning from how AWS evaluates
policies. It ran nothing against AWS.

1. **"Only what the stack made" was not true.** CloudFormation acts for whoever
   wrote the template, so a template could add a firewall rule to any existing
   security group, and place a host in any existing network or group. *Fixed in
   part:* a firewall rule now needs the lab's tag on the group. *Accepted and
   documented:* hosts in existing networks. Closing it needs a rule per resource
   kind of `RunInstances`, and the default network the lab uses carries no tag.
   The verifier found no way to terminate or delete anything the stack did not make.
2. **The documentation overstated,** in the spec, both READMEs and the concept
   page. *Fixed:* each now says what the key can still do.
3. **A role can outlive the key.** A role under the ceiling may trust another
   account and keeps working after the key is inactive. *Documented,* with the
   check that finds it. Limiting trust was a non-goal; the role can only call
   Bedrock. Also true: the user's remaining role permissions apply to any role
   under the name prefix, ceiling or not. None exists; the migration note now says
   to check.
4. **The key pair's permissions were direct and account-wide,** and the spec
   wrongly said they exist only with an administrator's key. *Fixed:* they now
   need CloudFormation; the spec is corrected. Whether they are needed at all is
   a question for the live run.
5. **Possible refusal in the live run:** `iam:PassRole`, now limited to EC2, is
   also checked when a role is added to an instance profile. Likely fine, not
   provable offline. *On the live run's watch list.*
6. **Possible, unlikely:** the policy write straight after role creation reads the
   ceiling just set. CloudFormation retries. *No change.*
7. **The migration note missed a stack that still exists** from the earlier
   version: the new permissions cannot delete its role. *Fixed in the README.*
8. **Test gaps:** any new EC2 action passed, and any read named `Describe…` or
   `Get…`. *Fixed:* EC2 actions are now two exact lists.
9. **No record yet, and the roadmap row.** *This file; the row is set to shipped
   in the pull request.*
10. **"Can spend money" understated it:** disks and other settings are not
    limited. *Reworded.*

Found sound by the verifier: the ceiling condition is supported on the three
actions it is on; no route to more permissions through the IAM actions, nested
stacks, change sets or a service role; every direct command in the README is still
allowed; the size is 2,620 characters against a limit of 6,144 at the time it looked.

## Decided on the owner's behalf

- **One tag condition was added,** where the approved spec declined tags in
  general. It closes the firewall-rule route the verifier found. Its risk: if
  CloudFormation adds the rule before the group's tag exists, creation is refused
  and the error names the action.
- **The key pair's permissions were narrowed,** which the spec had left alone. Its
  risk: deleting a stack that has an administrator's key could be refused; the
  live run includes one such stack.
- **Hosts in existing networks were left open** and documented.

## Lessons

- "Only through CloudFormation" limits who makes a call, not what the call is
  aimed at. Whoever holds the key writes the template.
