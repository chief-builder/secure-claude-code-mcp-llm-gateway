# Spec: operator-permissions-boundary

Status: **approved** (2026-12-03)

Intent and spec in one page: the problem is small and already stated on the roadmap.

## The problem

The AWS procedure is run by a user made for the lab, `secure-claude-lab-operator`,
with the permissions in `deploy/aws/operator-policy.json`. Two of those permissions
reach further than the lab needs. Both were found by the verifier in
`aws-single-host`, and the README warns about both today.

1. **It can make itself more powerful.** To create the host's role it may create a
   role named `secure-claude-lab-*` and write that role's policy. Nothing limits
   what the policy says. Someone holding the user's key could create a role that
   allows everything and start a host that uses it.
2. **Its EC2 permissions cover the whole account.** It may terminate any instance,
   delete any security group and open a port on any security group, not only the
   lab's.

It serves the capability "Hosted identity services" in `workflow/PRODUCT.md`.

## Behavior

**A ceiling on the host's role.** AWS calls this a *permissions boundary*: a
second policy attached to a role, which the role can never exceed whatever its own
policy says.

- A new file, `deploy/aws/host-boundary.json`, allows the two Bedrock invoke
  actions on Bedrock models and inference profiles, and nothing else.
- An administrator creates it once in the AWS console as the policy
  `secure-claude-lab-host-boundary`, in the same sitting as the lab's user.
- The template attaches it to the host's role.
- The lab user's policy allows creating a role, and writing or removing a role's
  policy, only when that role carries this boundary. It allows no action that
  edits a policy or changes a boundary, so the lab user cannot loosen its own
  ceiling.
- The lab user may hand a role to EC2 only, not to any other AWS service.

**EC2 changes only through the stack.** Every EC2 permission that changes
something is allowed only when CloudFormation makes the call on the user's behalf
(the AWS condition `aws:CalledVia`). The user's CloudFormation permissions cover
one stack name, `secure-claude-lab`. CloudFormation deletes only what its stack
made, so nothing else can be terminated or deleted. Read-only calls stay as they
are: the README's own checks use them directly.

*Changed after the verifier's pass (2026-12-03).* "Through the stack" does not by
itself limit what a template may point at: a template of someone's own design
could add a firewall rule to any existing security group. So a firewall rule may
now be added or removed only on a group tagged `project=secure-claude-lab`. This
is the one tag condition, where the non-goals below declined them in general. The
key pair's two permissions also gained the CloudFormation condition.

**Only the lab's instance sizes.** Starting an instance of any type other than
`t3.medium` or `t3.large`, the two the template offers, is refused.

**The procedure.** The README's section "A user made for the lab" gains the step
that creates the boundary, and now says to create the user's permissions as a
policy of its own and attach it. That is what was done in 0.5.0: the file is too
long for the kind of policy the README names today.

**What does not change.** The template's other resources, the host script, every
component, and the commands in the procedure.

## What it still leaves open

Stated in the README, not fixed here:

- Someone holding the lab user's key can still create a stack of their own design
  under the lab's name: hosts of the two sizes, in any number and any Region, with
  a role that can call any Bedrock model. The key can spend money. It can no
  longer take over the account, or delete or re-open what the lab did not make.
- Found by the verifier: such a stack can place its hosts in any existing network
  or security group, and a role under the boundary can be written to trust
  another account and outlives the key.
- The role's own policy names one model. The boundary names all Bedrock models, so
  that choosing a different model means changing one parameter, not a policy.

## Scope

- `deploy/aws/host-boundary.json` (new), `deploy/aws/operator-policy.json`,
  `deploy/aws/template.yaml` (one property on the role).
- An offline test that holds the rules above, with broken variants that must each
  be caught, as the template's test does.
- `deploy/aws/README.md`, the concept page `docs/concepts/servers-on-aws.md` with
  a diagram of the two layers, and the roadmap's live-run line.

## Non-goals

- Limiting the Region, the number of instances, or who a role may trust.
- Limiting by tags. It needs a different condition for each EC2 action and depends
  on how CloudFormation tags each resource as it creates it; "only through the
  stack" gives the same protection with one condition.
- (Dropped: the key pair's two permissions were narrowed after all, see above.)
- Any AWS call by Claude, and any live run in this task.

## How it is proven

AWS decides whether a policy works, and nothing offline can stand in for it. The
roadmap already places the proof in `aws-hardening-live-run`. Until then the
README's "Not yet run on AWS in this form" note covers this too. The risk is a
refused step during that run; the error names the permission, as in 0.5.0.

## Acceptance criteria

- [ ] The lab user's policy allows `iam:CreateRole`, `iam:PutRolePolicy` and
      `iam:DeleteRolePolicy` only with the boundary condition, and `iam:PassRole`
      only to EC2.
- [ ] It names no action that creates or edits a policy, attaches one, or sets or
      removes a boundary.
- [ ] Every EC2 action in it that is not a read carries the CloudFormation
      condition, and an instance of another type is refused.
- [ ] The template's role carries the boundary, and everything the role's own
      policy allows is inside the boundary.
- [ ] The offline test fails for each broken variant of the two policy files and
      of the role, and the checks tried are listed in the task's record.
- [ ] The policy fits the size AWS allows for a policy of its own (6,144
      characters without spaces).
- [ ] The README's procedure describes the new step, and the docs check passes.
- [ ] An independent verifier pass, with its findings answered in the record.
- [ ] Not in this task: the live proof, recorded as owed on the roadmap.
