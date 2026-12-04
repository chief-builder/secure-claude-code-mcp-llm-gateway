# Spec: host-unused-services

Status: **approved** (2026-12-04)

Intent and spec in one page: both problems were found on the 0.6.0 live host and
are stated on the roadmap. It serves "Hosted identity services" in
`workflow/PRODUCT.md`.

## The problem

1. **Two services of Amazon's image that the lab does not use are left on the
   host.** EC2 Instance Connect makes the SSH server ask a program for extra
   keys, for every user. The Systems Manager agent runs as root and would take
   commands from AWS if it could register. On the live host neither had any
   effect, but only by luck of two other things: the host's firewall rule happens
   to keep Instance Connect's user from the address it fetches keys from, and the
   host's role allows the agent nothing. An administrator of the AWS account
   could change the second from outside.
2. **Two things the stack makes cannot be found afterwards.** The launch template
   and the instance profile carry no tag, so the "nothing left" checks after
   deleting the stack would not see a leftover one.

## Behavior

**The host removes both services at set-up,** before the tunnel user and its key
exist. Removing, not switching off: a removed package cannot be switched back on
by a setting, and removing Instance Connect also takes its line out of the SSH
server's settings (tried in a container of the same image).

**Set-up stops if either is still there.** It checks that neither package is
installed and that the SSH server would ask no program for keys, for the tunnel
user and for the administrator. This joins the existing check that the server
applies the tunnel user's limits, and like it runs before the tunnel key is
written.

**The launch template gets the project's tag.** The template can do this itself.

**The instance profile is found by its name.** CloudFormation offers no tag for an
instance profile. Its name starts with the stack's name, as the role's does, so
the "nothing left" checks gain two lines: launch templates by tag, and instance
profiles by name.

**One more permission for the lab's AWS user:** `iam:ListInstanceProfiles`, to run
that last check. It only lists. The owner replaces the user's policy in the
console once more before the next AWS session.

**What does not change:** any component, the tunnel key's limits, the two Macs'
steps. The firewall rule that keeps the role's credentials to the gateway stays
as it is.

## Non-goals

- Removing anything else from the image. These two are the ones that give a way
  in from the AWS side.
- Protecting against an administrator of the AWS account, who can still replace
  the host. The README already says so.

## How it is proven

- **Rehearsal.** The container image does not ship the two services, so the
  rehearsal installs them first, as the AWS image has them, and then checks after
  set-up: neither package is installed, Instance Connect's programs and user are
  gone, and the SSH server asks no program for keys. The existing probes with
  the tunnel keys still pass.
- **The check is shown to be tested:** with the removal taken out of the host
  script, set-up must stop.
- **Template and policy tests** for the tag and the one new permission, with
  broken variants.
- **On AWS:** `two-mac-live-run`, which already lists "confirm what
  `host-unused-services` changed". The risk carried there: the AWS image may
  differ from the container's packages in a way that makes the removal fail, in
  which case set-up stops and the stack rolls back with the reason in its log.

## Acceptance criteria

- [ ] After set-up neither package is installed and the SSH server asks no
      program for keys; set-up stops otherwise.
- [ ] The launch template carries the project's tag.
- [ ] The README's "nothing left" checks cover the launch template and the
      instance profile, and the lab user's policy allows the new listing and
      nothing else new.
- [ ] The rehearsal passes in both its passes, and fails when the removal is
      taken out.
- [ ] The README's limits no longer say the two services rest on the firewall
      rule and the role.
- [ ] An independent verifier pass, with its findings answered in the record.
