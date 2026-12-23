# Outcome: host-setup-by-role

Status: built and verified on 2026-12-23; waiting for the owner's word to merge.

[Intent](intent.md) · [spec](spec.md) · [plan](plan.md)

## What was built

- `deploy/aws/host-setup.sh` takes a role: `identity` (Keycloak, the
  authorization server, the token signing key) or `gateway` (the two gateways,
  the two mocks, the AWS role). With no role it sets up everything on one host
  and writes the same files as before; the template on `main` still calls it
  that way.
- The tunnel between the two hosts. The identity host's user `lab-link` makes an
  SSH key and keeps the private half. The gateway host is given the public half
  and the authorization server's certificate authority, and accepts the key for
  a listener on its loopback port 8081 and nothing else. The identity host
  dials out from a unit that starts again when it ends.
- `deploy/aws/use-bedrock.sh` stops on a host that has no model gateway.
- The rehearsal has a third run: two containers as the two hosts, the public
  pieces carried from one to the other, the tunnel started from its unit's
  command, and the checks in the new `deploy/aws/rehearse-pair-checks.sh`.
  A stand-in for Keycloak lets the real authorization server start there.
- Pages: a section in `deploy/aws/README.md`, two diagrams and a table in
  `docs/concepts/servers-on-aws.md`, the new
  `docs/concepts/host-rehearsal.md`, and `deploy/aws/maintaining.md`.

No component code changed.

## The key design choice

The identity host dials the gateway host, not the other way round. Every piece
that passes is public and goes one way, and the gateway host, the one whose
code reads requests and model replies, holds nothing that opens the identity
host. The cost is that the identity host, made first, cannot be told the
gateway host's SSH key: it records the key at first contact and refuses
another afterwards. The owner chose this on 2026-12-23 (the spec's first
question).

## Decided on the owner's behalf

- **A gateway host's public folder holds three files.** The given `as-ca.pem`
  is written there because the gateways' units already name that path. The
  spec said two files; it was corrected.
- **The rehearsal takes about a quarter of an hour, not seven minutes,** here
  and in CI, where it is one job, `host-rehearsal`, as before. Splitting it into
  two jobs would halve the wait but changes the names of the checks that branch
  protection requires, which is the owner's to change. Left as one job.
- **The gateway role is always rehearsed with an identity container's real
  pieces,** never alone, and with a second laptop's tunnel key.
- **The two-host network's range is Docker's choice.** A fixed range stopped a
  second rehearsal on the same machine; it was met when the verifier's run and
  one of mine overlapped.
- **Three lines of `start_services` read differently on one host:** the log
  line "starting the six services" is now "starting the lab's services". The
  order of starts and waits is as it was. That function cannot run in a
  container and is read as text, as before.

## Checks run

All on 2026-12-23. Offline; nothing ran on AWS.

- `bash deploy/aws/rehearse.sh` on this Mac, whole: 1,371 checks passed and none
  failed (333 for one host and one Mac, 374 with two Macs, 664 for the two hosts),
  in 13 minutes 54 seconds. This is the final code.
- The same in CI on Linux, before the verifier's findings were answered: the
  `host-rehearsal` job passed in 14 minutes 44 seconds. CI on the pull request
  runs it on the final commit.
- `shellcheck deploy/aws/*.sh`: clean. `uv run ruff check`: clean. The docs
  check: no problems. The `tools` suite, which reads the host script: 188 passed.
- Not run here: the six component suites. No component file changed; CI runs
  them on the pull request, on Linux and Windows.
- Not run: anything on AWS. The template still calls the script with no role.
  That a stack can carry the two public pieces from one host to the other is
  `two-host-stack`'s question, and a live run is `two-host-live-run`.
- Before the build, on 2026-12-23, a probe in an Amazon Linux 2023 container
  showed that the key's options alone, and the server's settings alone, each
  allow only the listener on `127.0.0.1:8081`.

## Each new check, weakened on purpose

Each line is one deliberate mistake in a copy of `host-setup.sh`, run through
the rehearsal's checks for that role. The working folder was never changed.
The two lines on openssl and on recording the key were run on the final code;
the others before the verifier's findings were answered, on code whose checks
of these things did not change afterwards.

| What was weakened | A check that failed |
|---|---|
| Any first word is taken as a role | "a misspelt word", "a misspelt role", and seven more |
| Any address is taken as the gateway's | "a public address"; "none of those created a user, a folder or an environment" |
| Any text is taken as the link key | "a link key with a quote in its comment" |
| The certificate authority's form is not checked | "none of those created a user, a folder or an environment" |
| Its outline is not checked | "a certificate whose inside is not one" |
| It is not read by openssl | "a certificate request called a certificate" |
| The link key may listen anywhere, and the server's settings do not close forwards out | "the key's options alone, and a shell: no listener on another port", and three more |
| The server's settings let the link user listen anywhere, and the key's options do not close forwards out | "the server's settings alone, and a shell: no listener on another port"; "the key's options alone, and a shell: no forward out to the public folder's port" |
| A setting the SSH server must report for the link user is left out | set-up stops: "The SSH server would not apply 'permitlisten 127.0.0.1:8081' to the link user" |
| A gateway host also makes the identity host's things | "no user, folder or unit for the authorization server", "no signing key and no client key file anywhere", and seven more |
| An identity host also makes the gateway host's things | "each secret exists once, where it belongs", "the switch says so and stops", and seven more |
| The identity host lets the authorization server's user reach the metadata address | "two rules, in order: root, then refuse" |
| The link's private key is readable by others | "/opt/lab/link/.ssh/link.key is '644 lab-link', expected '600 lab-link'" |
| The tunnel's command does not record the gateway host's SSH key | "the identity host recorded the gateway host's SSH key at this first contact" |

One deliberate mistake could not be caught and is not a weakening: with
`StrictHostKeyChecking=no` in place of `accept-new`, all 627 checks passed.
The SSH client refuses to forward once a recorded key has changed, whatever
that setting, so the tunnel to an impostor is refused either way. The setting
is in the expected copy of the unit, where a change shows in review. It also
means the check "does not open the tunnel to a machine with a different SSH
key" was not itself seen to fail: the mistake that would make it fail is
caught one step earlier, where the key is recorded.

## The verifier's findings

An independent verifier tried to refute the work on 2026-12-23. Its verdict:
the core held, with these findings. Each was answered.

1. **The link key's options alone do not stop a socket file being made on the
   gateway host,** and two pages said either limit alone refuses everything.
   Confirmed. It is the gap already listed for a laptop's key: the file is
   private to `lab-link` and nothing listens for it, and the server's settings
   stop it. *Answer:* both pages now say so, and the rehearsal has the check
   "known: the link key's options alone do not stop a socket file being made".
2. **The impostor check passed with no SSH server at the address at all.**
   Confirmed: no listener appearing counted as a refusal, whatever the reason.
   *Answer:* a control before it. The same command, made to forget the key it
   recorded, must open the tunnel to the machine with the new key.
3. **The check of the certificate authority let through a certificate request,
   a public key and a damaged certificate, each labelled as a certificate.**
   Confirmed. *Answer:* before it makes anything, the script now asks openssl
   whether the certificate vouches for itself, signature included. The
   rehearsal gives it a request, a public key, a certificate another one
   signed and a damaged one. My first test for "another one signed" was itself
   wrong (it used the authority's own key and name) and is corrected.
4. **A gateway host with a second laptop was never rehearsed.** *Answer:* the
   gateway container is now set up with two laptops' tunnel keys.
5. **Three lines of `start_services` differed on one host:** two log lines and
   the order of two waits. *Answer:* the order of the waits and the place of
   "starting Keycloak" are put back. One log line stays reworded, "starting the
   lab's services", because a host of one role does not start six.
6. Smaller points. A comment pointed to a page with no such entry: it now
   points to the README's section. An address with a leading zero
   (`10.08.1.1`) was accepted: refused now, with a check. A link key with a
   hollow body (`ssh-ed25519 AAAA`) is accepted, as a laptop's tunnel key is
   today; the SSH server ignores such a line and set-up stops at the wait for
   the tunnel. **Accepted, not changed:** it fails closed, and the two keys
   should be checked alike in one change. Filed in the roadmap's backlog.

What the verifier tried that held: every other form of the three inputs; every
listener and forward the link key might open, in all four arrangements of the
limits; a laptop's key against the link's port and user; port 8081 taken first
by a local user, which fails closed. It could not check tunnel devices,
`systemd`, or AWS.

## What remains

- `two-host-stack` and `two-host-live-run`, as the roadmap has them.
- The rehearsal's length in CI, about a quarter of an hour in one job.
- The backlog line on public keys with a hollow body.
