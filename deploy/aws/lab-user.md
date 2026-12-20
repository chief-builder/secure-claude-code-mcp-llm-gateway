# A user made for the lab

Part of [the lab's servers on one AWS host](README.md): done once, before its step 1.

An administrator can run every step of the guide, but a user made for the lab is cleaner
and is removed afterwards. Its permissions are written so that its access key is
worth less than an administrator's:

- **It cannot make itself more powerful.** It must create the host's role, but only
  a role that carries a ceiling, which AWS calls a
  [permissions boundary](../../docs/glossary.md#permissions-boundary):
  [`host-boundary.json`](host-boundary.json) allows calling Bedrock models and
  nothing else, and no policy on the role can add to it. The user cannot edit the
  ceiling or take it off a role, and can hand a role to EC2 only.
- **It changes EC2 only through the lab's stack.** Creating, changing and deleting
  work only when CloudFormation does them for a stack named `secure-claude-lab`,
  and CloudFormation deletes only what that stack made. So it cannot terminate
  another instance, or delete another security group or key pair.
- **It adds a firewall rule only to a group tagged for the lab.**
- **It starts only the lab's two instance sizes.**

That is narrower, not safe. CloudFormation acts for whoever wrote the template,
so someone holding the key can still:

- **Run hosts of their own design** under the lab's stack name: of those two
  sizes, but in any number and Region, with any disk, and placed in any network
  or security group the account already has, next to whatever else is there.
- **Call any Bedrock model** from such a host, at your expense.
- **Leave a role behind.** A role under the ceiling may be written to trust
  anyone, including another AWS account, and it keeps working after the key is
  made inactive. It can do no more than call Bedrock models. The
  [last check after deleting the stack](README.md#6-delete-everything) lists roles for this
  reason: it must print nothing.

Keep the key only while you need it, and make it inactive between sessions. In
the AWS console, signed in as an administrator:

1. IAM → Policies → Create policy → JSON. Paste the contents of
   [`host-boundary.json`](host-boundary.json). Name it exactly
   `secure-claude-lab-host-boundary`: the template and the user's policy both look
   for that name.
2. Create a second policy the same way from
   [`operator-policy.json`](operator-policy.json), named
   `secure-claude-lab-operator-policy`. It is too long to be typed into a user as
   an inline policy. It was enough for what was last run on AWS, which
   [the list of last runs](README.md#when-each-part-was-last-run) gives. If a step is refused, the error names the missing
   permission.
3. IAM → Users → Create user. Name it `secure-claude-lab-operator`. Do not give it
   console access. Attach `secure-claude-lab-operator-policy` to it directly, and
   nothing else.
4. On the user's Security credentials tab: Create access key, for the command
   line. The secret is shown once.

If the user exists from an earlier version of this page: do step 1 above, then
open the user's policy, choose Edit, replace the JSON with the current file and
save.

When the lab is finished for good, delete the user, then both policies.

On the Mac, store the key under its own profile name. Type the two values when
asked; do not paste them anywhere else.

```sh
aws configure --profile secure-claude-lab
```

Then, in every terminal you use for the guide's steps:

```sh
export AWS_PROFILE=secure-claude-lab
```

When you have finished and deleted the stack, delete the access key and the user in
the console, and remove the profile's entries from `~/.aws/credentials` and
`~/.aws/config`.
