# Outcome: host-unused-services

Consumes: [spec.md](spec.md)
Date: 2026-12-04

## What was built

- **`deploy/aws/host-setup.sh` removes EC2 Instance Connect and the Systems Manager
  agent,** right after installing its own software and before any user exists.
  It stops if either package is still installed. The existing check of what the
  SSH server applies to the tunnel user now also requires that the server asks no
  program for keys, and a new check requires the same for the administrator's
  account. Both run before the tunnel key is written.
- **The launch template carries the project's tag** (`deploy/aws/template.yaml`).
- **The README's "nothing left" checks gain two lines:** launch templates by tag,
  and instance profiles by the stack's name.
- **The lab's AWS user may list instance profiles**
  (`deploy/aws/operator-policy.json`, `iam:ListInstanceProfiles`), for the second
  of those lines. The owner replaces the user's policy in the console before the
  next AWS session.
- The README's limit about the two services is rewritten: they are removed, and
  the removal has not yet been run on AWS.

No difference from the spec.

## What was run

Offline, on the final branch: tools 182 passed (the template and policy tests
among them); lint, `shellcheck` and the documentation check clean. No component
changed, so the component suites were not rerun.

**Before writing the spec,** in a container of the same image: both packages
install from Amazon's repository; nothing requires either; removing Instance
Connect takes its two lines out of the SSH server's settings and removes its
user.

**Rehearsal.** `bash deploy/aws/rehearse.sh`, both passes `REHEARSAL PASSED`: 307
checks as one Mac and 348 as two. The container image does not ship the two
services, so the rehearsal installs them first and shows, before set-up, that
both are installed and that the SSH server asks Instance Connect's program for
keys. After set-up: neither package nor Instance Connect's policy package is
installed; its programs and its user are gone; no file of the SSH server's names
a program for keys; the server asks none for the default, the tunnel user, the
administrator and root; and no agent process runs. The tunnel keys' probes pass
as before.

**Checks tried.**

1. The removal step taken out of the host script: set-up stopped with "The SSH
   server would not apply 'authorizedkeyscommand none' to the tunnel user", and
   the rehearsal failed.
2. Four broken variants of the template (the tag removed, emptied, given another
   resource type, and a fixed name added), inside its test.
3. A new IAM action for the lab's user that is not on the test's list is reported
   by the existing policy test.

## Not proven here

- The removal on the AWS image, whose packages may differ from the container's:
  if it fails there, set-up stops and the stack rolls back with the reason in
  its log. `two-mac-live-run` shows it.
- The launch template's tag as AWS applies it, and the two new "nothing left"
  lines with the lab user's replaced policy. The same run.
- The agent as a running service. In the container it is installed but not
  started; on AWS it runs, and removing the package is expected to stop it.
