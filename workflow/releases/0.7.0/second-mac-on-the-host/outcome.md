# Outcome: second-mac-on-the-host

Consumes: [plan.md](plan.md)
Date: 2026-12-03

## What was built

A second Mac can be named when the AWS host is created. It brings three public
values of its own: an address allowed to reach SSH, a tunnel key and a client
key. Left out, the stack and every file the host generates are exactly as before.
No component's code changed.

- **`deploy/aws/template.yaml`:** three optional parameters, `SecondAddress`,
  `SecondTunnelPublicKey` and `SecondClientPublicKey`; a second firewall rule for
  port 22, made only when a second address is given; the two keys handed to the
  host script.
- **`deploy/aws/host-setup.sh`:** reads the second Mac's two keys. Both Macs' tunnel
  keys go into the one tunnel user's key file, each on its own line with every
  limit. Both client keys are registered with the authorization server.
- **`deploy/aws/README.md`:** a section "A second Mac", with what the second person
  runs, what the owner adds, and how each side checks what it received. The
  parameters block reads an optional `second` folder. The command for a changed
  address names every parameter.
- **`docs/concepts/servers-on-aws.md`:** a diagram of two Macs on one host.

**What the host script refuses, before anything is made:** one of the second Mac's
keys without the other; a second tunnel key that is the first one again, is not
one plain public key, or is of another kind; a second client key file that holds
a private field, more or fewer than one key, or is not a key file; and two client
keys that are the same key or carry the same key ID.

## The five choices, as approved

Three optional parameters, not lists. One tunnel user with two keys. A key
belongs to a Mac, not to a person, which the README, the concept page and the
root README's Known limitations now state. The second Mac's keys are given at
creation. The values are carried by a trusted means, and the tunnel key's
fingerprint is compared on both Macs.

## Differences from the plan

- **The check of the two client keys uses the system's Python.** To refuse a
  repeated key or key ID before anything is made, the script must read the key
  files before it has installed its own Python. It uses `python3` from the image,
  which Amazon Linux 2023 has, and only when a second Mac is given. The same
  check runs again, as before, when the keys are installed.
- **The command for a changed address now also names `Repository` and
  `InstanceType`.** An update resets any parameter it does not name to its
  default, so a host created with the larger size would have been replaced by
  the smaller one. Found while adding the three new names; older than this task.
- **Two rehearsal probes got a time limit.** A tunnel key written without its
  limits, tried on purpose, left the "no terminal" probe waiting for ever
  instead of failing. It now gives up after 15 seconds.
- **The rehearsal runs twice,** once for one Mac and once for two, so it takes
  about twice as long: around four minutes here.

## What was run

Offline, on the final branch: authorization server 111 passed; tools 178 passed;
lint, `shellcheck` on the AWS scripts and the documentation check clean. The
gateway, broker, sign-in and mock suites were not rerun: nothing they cover
changed.

**New tests.**

- The template: the three parameters' patterns and defaults, the second rule
  under its condition, the condition itself, and the two keys reaching the host
  script, with 19 broken variants that must each be caught.
- The README's own parameters block, run on made-up public files with and
  without a second folder: what it writes is accepted by the template's
  patterns, and the second Mac's three values are all given or all empty.
- The address command names every parameter of the template.
- The authorization server: two registered client keys each exchange; an
  assertion signed by one key under the other's key ID is refused, either way
  round; and a key that was never registered is refused under any ID.

**Rehearsal.** `bash deploy/aws/rehearse.sh`, both passes `REHEARSAL PASSED`: 294
checks as one Mac and 335 as two, on the final scripts. With one Mac, every generated file equals its
expected copy and the second key, never installed, gets nowhere. With two, the
second key was put through the nine probes the first gets under both limits and
under each limit alone with a shell given back, with one control of its own under
no limits. The probes for a socket file, and the other controls, use the first
key only.

**Checks tried.** Each was made, the named check failed, and the file was
restored:

1. The key-ID lookup in the authorization server replaced by "any registered
   key that verifies": the new two-key test failed.
2. The second tunnel key written without its limits: seven rehearsal checks
   failed, among them the key file comparison and, with the key's options alone
   and a shell, a command and a port back through the second key.
3. One of the second Mac's keys accepted without the other: its refusal failed.
4. The first Mac's tunnel key accepted again as the second: its refusal failed.
5. The early check of the two client keys removed: the rehearsal's "none of
   those created a user, a folder or an environment" failed, because the later
   check refuses only after users exist.
6. The 19 broken variants of the template, inside its test.

Rounds 3 to 5 stop the rehearsal early, as it is written to do when set-up does
not finish, so each was run on its own.

## The verifier's pass

An independent verifier agent, without Docker or AWS, read the host script as
someone who controls the three new parameters, simulated its changed parts, and
tried 19 changes of its own to the template. It found no way to inject a command,
to get a key into the tunnel user's file without its limits, or to register an
extra or private client key. Its findings:

1. *Two Macs behind one router have one public address, and the template would
   then ask for the same firewall rule twice, which EC2 is believed to refuse.*
   Likely here, since both Macs are the owner's. The second rule is now made only
   when the second address is given and differs from the first; the README says
   a shared address is fine. Not checkable without AWS either way; on the live
   run's list.
2. *A second client key file starting with a byte-order mark passed the early
   check and failed the later one,* after users had been made. The early check
   now reads the file as plain text, as the later one does, and the rehearsal
   tries it.
3. *"The host does not record which Mac's key a request came through" was too
   broad:* the SSH server logs which key opened a connection. Reworded.
4. *The rehearsal did not compare the registered client key file with what was
   given.* It now does, byte for byte with one Mac, and key by key with two.
5. *"Every probe the first gets" overstated the second key's coverage.* Reworded
   above.
6. *A second address without keys, or keys without an address, is accepted by
   the template.* Left as it is: the first opens the port to a key nobody has,
   the second installs keys nobody can reach with. The README now says to give
   all three or none.
7. *Smaller:* a second client key with no stated use would be skipped silently
   by the authorization server, so the early check now requires the key ID, use
   and algorithm; the second Mac's address block is split so that a paste cannot
   swallow its own next line; the sentence on changing the second address was
   misleading; `workflow/PROJECT.md` gave the rehearsal's old duration. All
   corrected. Not changed: the "same key" refusals compare text, which the
   verifier judged to have no security effect.

## Not proven here

- The second firewall rule on AWS, a second machine connecting, and both users
  signed in at once. These are `two-mac-live-run`. The README and the concept
  page say the second Mac has not yet been run on AWS.
- That EC2 accepts the stack when both Macs share one address, and when they
  do not.
- That the image on AWS has `python3` where the script now looks for it. The
  container image has it; the live run will show the host's.
