# Outcome: tunnel-only-ssh-key

Consumes: [plan.md](plan.md)
Date: 2026-12-03

## What was built

- **A tunnel-only user on the host.** `lab-tunnel` has no shell. Its key may forward
  to five loopback ports, the four services and the public files, and nothing
  else. The limits are set on the key (`restrict`, a forced command that does
  nothing, a listen limit, and one `permitopen` per port) and again in the SSH
  server's settings for that user.
- **The limits are in force before the key is.** `host-setup.sh` writes the
  server's settings, checks them with `sshd -t`, asks the server what it would
  really apply to that user and stops if a setting is missing, reloads the server,
  and only then writes the key.
- **A public-folder service.** A sixth small service, as its own user, serves the
  four certificate-authority files and the ready marker on `127.0.0.1:8090`, so the
  Mac fetches them through the tunnel.
- **An optional administrator's key.** The template takes `TunnelPublicKey`,
  required, and `AdminPublicKey`, empty by default. With none given, no EC2 key pair
  is made and the host is launched without one.
- **The rehearsal** runs a real SSH server in the container and now makes 290
  checks. The template test refuses 57 weakened templates.
- **Documentation.** The AWS procedure, rewritten for the two keys; the page on
  what moves to AWS; the root README's limitation.

No file under `components/` changed.

## Differences from the plan

- **The key carries two more options than planned,** a forced command and a listen
  limit. Without them the key's options alone still allowed a command, given a
  shell, and a port opened back toward the Mac. See Verification.
- **The server's settings are applied before the key is written,** not at the end
  of set-up, and set-up checks that the server would really apply them.
- **"Each limit alone is enough" has one exception,** now stated in the README:
  with the key's options alone, the key's holder can still make a socket file in a
  folder that user can write. Only the server's settings stop that.

## Decided on the owner's behalf

- A forward back is refused on the key by allowing a listener only on port 1,
  which that user cannot take. A key has no plain way to say "none".
- The tunnel key's form is held tighter than a general SSH key's: one line, type
  `ssh-ed25519`, and a comment of letters, digits and `@._-` only, because the
  value is placed in the root start-up script and in a file the SSH server reads
  as options.
- The public-folder service is Python's own static file server. It shows a
  listing of the folder, which holds only public files.

## What was run

Offline, on the final code: the rehearsal, 290 checks, `REHEARSAL PASSED`; `tools`
86 passed; `gateway` 221, `oauth-as` 98, `mock-mcp` 28 and `mock-llm` 27 passed;
`broker` 127 passed and 15 skipped (hardware); `oauth-lab` 34 passed and 11 skipped
(need Keycloak); lint, `shellcheck` on the five scripts and the documentation check
clean. The README's blocks that need no AWS were pasted into an interactive shell,
with and without an administrator's key, and the parameters they wrote matched the
template's patterns.

**Against a real SSH server, in the rehearsal's container** (OpenSSH 9.9), every
client and connection stopped between runs:

| Limits in place | Allowed ports | Another port | The SSH server itself | A command | A terminal | A port back | A socket file |
|---|---|---|---|---|---|---|---|
| Both | reached | refused | refused | refused | refused | refused | refused |
| Neither, and a shell (control) | | reached | reached | ran | | opened | made |
| The key's options alone, and a shell | reached | refused | refused | refused | refused | refused | **made** |
| The server's settings alone, and a shell | reached | refused | refused | refused | refused | refused | refused |

A key the host was never given got nowhere in each.

**Not run on AWS.** By the plan, the live proof is in `aws-hardening-live-run`. The
README says so at its top.

## Checks shown to be tested

Changes were each made on their own to the host script, the rehearsal run, and the
file restored.

- **Nineteen for this task, all caught.** Twelve before verification: the options
  without `restrict`; a port added to both limits; the settings allowing any
  forwarding; a shell for the tunnel user; the key file readable by all; the key
  matched line by line; the public service on every address, or serving the whole
  lab folder; the settings file writable by all; the administrator account given
  the key; both limits dropped; the tunnel user in a privileged group. Seven after
  it, aimed at the live checks: the key's options without the listen limit, and
  without the forced command, each caught by the live SSH check for that limit
  alone; the server's settings loosened in two ways, each stopped by set-up's own
  check of what the server would apply; a forbidden port added, caught by the live
  check in every configuration; the key written before the settings; and that
  check of the effective settings removed, not caught at first and now caught by
  a check that reads the script.
- **The 34 from the previous task, run again** against this task's rehearsal as it
  stood before the SSH tests were rewritten: 30 caught. Three not caught are the
  redundant checks that task's record describes, where a second check behind the
  removed one still holds the rule. One could not be applied as written, the login
  shell for service users, because that text now occurs three times; the tunnel
  user's variant of it is among the nineteen above.

## Verification

An independent verifier agent ran its own probes against the container's SSH
server. With both limits it found the tunnel key able to do only what was claimed.
It also found the following.

1. *The key's options alone allowed a port back toward the Mac.* "Each alone is
   enough" was false. Fixed with a listen limit on the key, and proven by a live
   check that now fails without it.
2. *A window during set-up.* The key was written early and the server's settings
   took effect at the very end. In between, the key's holder could have opened a
   port on the host and stood in for the mock model or the tool server before
   they started, receiving the shared secret meant for them. Fixed by the order
   described above; a check reads the script for that order.
3. *The three-configuration test tested only the first.* Connections opened under
   both limits stayed alive and answered for the other two, and four of the
   "refused" checks could not fail. The SSH tests were rewritten: everything is
   stopped between runs and that is itself checked, each probe uses a port never
   used before, every target is shown to answer when asked directly, and a run
   with no limits shows the probes getting through.
4. *The key's options did not stop a command; the missing shell did.* A forced
   command is now on the key, and each limit is tested with a shell given back.
5. *Nine weakenings of the template passed its test,* among them the host launched
   from other launch settings, a different default repository, and another role.
   All are now refused.
6. *The documents overstated or lagged:* "each alone is enough", the rehearsal's
   numbers, "nothing else" for a folder that also holds the ready marker, and the
   lab's AWS profile on the Mac as a way to replace the host. Corrected.
7. *Not knowable without AWS:* whether Amazon's image gives another way in through
   EC2 Instance Connect or the Systems Manager agent, and that `ec2-user` really
   accepts no key. Added to the last task's list and to the README.

## Limits

- Not proven on AWS. The first creation in this form may fail and need a fix.
- With the key's options alone, a socket file can still be made on the host. Both
  limits are in place in every set-up that completes.
- Two of the rehearsal's new checks read the host script as text: the order in
  which the key is written, and that set-up stops when a setting would not apply.
  They hold those lines, not the behavior on a live host.
- A tunnel key with a valid form but a wrong body is accepted by set-up. It opens
  nothing; the tunnel simply does not connect.
