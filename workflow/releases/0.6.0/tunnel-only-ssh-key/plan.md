# Plan: tunnel-only-ssh-key

Date: 2026-12-03
Playbook: feature (small: intent, spec and plan are this one page)
Release: 0.6.0 · Roadmap line: tunnel-only-ssh-key · Capability: Hosted identity services
Status: **waiting for approval** — this changes who holds which key

## Intent

**Problem.** To reach the AWS host, the Mac holds one SSH key. That key carries
the tunnels, and it also signs in as `ec2-user`, an account that can become root.
So while a session is open, whoever controls the Mac controls the host and can read
the token signing key. Moving the servers to AWS was meant to take those keys out
of the laptop's reach; this one key puts them back. The verifier of
`aws-single-host` found it.

**Success looks like.** In the ordinary procedure the Mac holds a key that can do
one thing: forward five loopback ports. It cannot run a command on the host, open
a shell, or reach any other port. Nobody holds a key that signs in as an
administrator unless the owner asks for one when creating the host.

**The decision.** The owner chose, on 2026-12-03, no administrator's key by default
over keeping one on the Mac and deleting it after use.

## Behavior

1. **A tunnel-only user on the host.** `lab-tunnel` has no shell. Its one accepted
   key is limited twice over, in the key's own options and in the SSH server's
   settings for that user: local forwarding only, to five named loopback ports; no
   command, no terminal, no agent or X11 forwarding, no forwarding back toward the
   Mac.
2. **The public certificates come through the tunnel.** A sixth small service on
   the host serves the public folder, the four certificate-authority files and the
   ready marker, on `127.0.0.1:8090`, as its own user. The Mac fetches them with
   `curl` through the tunnel. Nothing private is in that folder; the rehearsal
   already holds that.
3. **The administrator's key is optional.** The template takes
   `TunnelPublicKey`, required, and `AdminPublicKey`, empty unless given. With it
   empty the stack makes no EC2 key pair, and `ec2-user` accepts no key at all.
   With one given, things are as today for that key.
4. **The procedure changes to match.** The Mac makes a tunnel key. It checks the
   host's SSH identity against the AWS console output as today, opens the tunnels
   as `lab-tunnel`, and fetches the certificates through them. The sections that
   need an administrator, looking at the host, reading a failed set-up's log and
   the switch to Bedrock, say to create the stack with `AdminPublicKey`.

**What does not change.** Every service's command, user, keys and port. The rule
that keeps the AWS role to the gateway's user. The one inbound rule in AWS: port 22
from the owner's address.

## How it will be done

| # | Unit | Check |
|---|------|-------|
| 1 | Template: the two parameters, a condition on the key pair, the tunnel key passed to the host. Its test pins the new patterns and start-up script, and gains broken variants: an administrator's key made required, the condition removed, the tunnel key's pattern loosened | the tools tests pass; each new variant is refused |
| 2 | Host script: the `lab-tunnel` user and its key file, the SSH server's settings for that user checked with `sshd -t` before they are used, and the public-folder service. Expected copies for the new unit, the key line and the SSH settings | `shellcheck`; the rehearsal passes |
| 3 | Rehearsal, with a real SSH server running in the container and a throwaway key pair: the tunnel key forwards to an allowed port; is refused a shell, a command, a forward to any other port (the tool server's 8767, and 22), and a forward back; and a key that is not the tunnel key is refused. The public service answers on `127.0.0.1:8090` with the four files and nothing else | each of those as a check; then each protection removed in turn makes the rehearsal fail |
| 4 | Documentation: the procedure, the page on what moves to AWS (its "not yet better" paragraph becomes true by default), the root README's limitation, the operator policy if its needs change | documentation check; the README's non-AWS blocks pasted into an interactive shell |
| 5 | Independent verification; findings answered; roadmap; pull request | every CI line read, `host-rehearsal` now required |

**Live proof comes later, on purpose.** The roadmap puts this release's one AWS
session in its last task, `aws-hardening-live-run`. Until then the changed template
and host script are proven by the template test and by the rehearsal, which for
this task runs a real SSH server. That is stronger than usual for a rehearsal, but
it is not AWS: the first creation with these changes may fail and need a fix, as
happened in 0.5.0. The README will say the procedure has not yet been run on AWS
in this form.

## Non-goals

- A second person or a second Mac.
- Removing `ec2-user`, or any other way in for an administrator than a key given
  at creation.
- Changing how the host's SSH identity is checked.
- The lab's AWS user and its permissions: the next task.

## Risks

- **The SSH settings lock everyone out.** Bad settings could stop the SSH server
  from starting. They are checked with `sshd -t` before the server is reloaded,
  and a failure fails the set-up, which fails the stack. With no administrator's
  key there is then no way in to look; the README will say to create with one when
  debugging.
- **A forward the limits do not cover.** The two layers of limits are there so one
  mistake does not open a shell. The rehearsal tries each forbidden thing against
  a real server.
- **Amazon Linux's SSH server differs from the container's.** Same package, but
  the host's start-up configuration may add settings. Early signal: the first live
  creation.

## Acceptance criteria

- [ ] The rehearsal shows, against a running SSH server: the tunnel key forwards
      to an allowed port and is refused everything else listed in unit 3.
- [ ] With no administrator's key given, the template makes no key pair and names
      none for the host. (Template test.)
- [ ] The certificates fetched through the tunnel are the four public files.
- [ ] Each new protection is shown to be tested.
- [ ] All suites, lint, `shellcheck`, the documentation check and the rehearsal
      pass, locally and in continuous integration.
- [ ] The documents no longer say the Mac holds the administrator's key in the
      ordinary procedure, and do say this form is not yet proven on AWS.
