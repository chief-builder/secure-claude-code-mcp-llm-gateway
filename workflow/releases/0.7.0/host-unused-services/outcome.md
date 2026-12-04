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

## Differences from the spec

Three additions, all from the verifier's pass below: the removal takes only the
packages it names; the host script stops the agent's processes itself and stops
set-up if one is still running; and the check for the administrator's account
reads the server's answer whole before searching it.

## What was run

Offline, on the final branch: tools 185 passed (the template and policy tests
among them); lint, `shellcheck` and the documentation check clean. No component
changed, so the component suites were not rerun.

**Before writing the spec,** in a container of the same image: both packages
install from Amazon's repository; nothing requires either; removing Instance
Connect takes its two lines out of the SSH server's settings and removes its
user.

**Rehearsal.** `bash deploy/aws/rehearse.sh`, both passes `REHEARSAL PASSED`: 312
checks as one Mac and 353 as two; one more of each after the change described
under "What continuous integration found". The container image does not ship the two
services, so the rehearsal installs them first and shows, before set-up, that
both are installed and that the SSH server asks Instance Connect's program for
keys. After set-up: neither package nor Instance Connect's policy package is
installed; its programs and its user are gone; no file of the SSH server's names
a program for keys; the server asks none for the default, the tunnel user, the
administrator and root; and nothing runs under the agent's name or its worker's, where a stand-in for
each was running before set-up. The SSH server's own package, marked beforehand as a mere
dependency, is still installed. The tunnel keys' probes pass as before.

**Checks tried.**

1. The removal step taken out of the host script: set-up stopped with "The SSH
   server would not apply 'authorizedkeyscommand none' to the tunnel user", and
   the rehearsal failed.
2. Four broken variants of the template (the tag removed, emptied, given another
   resource type, and a fixed name added), inside its test.
3. A new IAM action for the lab's user that is not on the test's list is reported
   by the existing policy test.

4. *After the verifier's pass.* The three stops inside the host script (a package
   still installed, the agent still running, a program asked for keys for the
   administrator) and the agent's stopping taken out together: three rehearsal
   checks failed, one for each stop. These three are checks of the script's
   text, because a removal that works never reaches them.
5. *After the verifier's pass.* The removal allowed to take unused dependencies:
   it took the SSH server, and set-up stopped.
6. Three weakenings of the listing permission (removed, narrowed to roles,
   limited to calls through the stack), inside the policy test.

7. *After the first run in continuous integration.* The script's own stopping of
   the agent taken out, its check kept: set-up stopped with "The Systems Manager
   agent is still running".

**What continuous integration found.** The first push failed there, in both
runs, on one line: the rehearsal started the real agent and expected to find it
running, and on that machine the agent did not stay up. On this Mac it did. The
rehearsal now starts two stand-ins instead, do-nothing processes under the
agent's name and its worker's. Removing a package does not stop a stand-in, so
only the script's own step does, which round 7 shows.

## The verifier's pass

An independent verifier agent tried the changed lines in containers of the same
image. Its verdict was "does not hold", for the first finding:

1. *The new check for the administrator's account failed at random on a correctly
   set-up host:* 9 times in 4,000 on an idle machine and half the time on a busy
   one. The script searched the SSH server's answer while the server was still
   writing it; the search stopped at the first match, the server was cut off, and
   the script took that for a failure. On AWS this would have rolled back good
   stacks with a misleading message. Fixed by reading the answer whole first, as
   the tunnel user's check always did. Added to the pitfalls in
   `workflow/PROJECT.md`.
2. *Two of the three new stops had no test that would notice their removal.* Each
   now has one; see round 4 above.
3. *The removal also took "unused dependencies",* which on the AWS image could be
   packages the lab needs; the rehearsal hid it by installing those by name. The
   removal now takes only what it names, and the rehearsal marks the SSH server
   as a dependency to show it survives; see round 5.
4. *Nothing checked that the agent's processes stop,* and the rehearsal's line for
   it could not fail, the agent never having been started. The script now stops
   them and checks; the rehearsal starts stand-ins for them first.
5. *Smaller:* the rehearsal's search of the SSH server's files ignored a setting
   written in lower case, now covered; the policy test did not require the new
   permission, now it does. Not changed: an extra tag on the launch template is
   accepted by its test, and a host with no user numbered 1000 would pass the
   administrator's check, which cannot happen on the AWS image.

## Not proven here

- The removal on the AWS image, whose packages may differ from the container's:
  if it fails there, set-up stops and the stack rolls back with the reason in
  its log. `two-mac-live-run` shows it.
- The launch template's tag as AWS applies it, and the two new "nothing left"
  lines with the lab user's replaced policy. The same run.
- The real agent as a service that `systemd` runs, with its worker process. The
  rehearsal uses stand-ins.
