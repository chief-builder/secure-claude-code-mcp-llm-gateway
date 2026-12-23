# Notes: host-setup-by-role

Next action: unit 2 — the identity role's checks in `rehearse-checks.sh` and its
expected files.

## Decisions made while building

- Unit 1 changed the whole of `host-setup.sh` for the two roles at once, not only
  the role word: the lists chosen by role and the functions for the link are one
  change to one file. Units 2 to 4 add the checks that prove each role. The
  one-host form was proven unchanged at unit 1: both runs of the rehearsal passed
  on 2026-12-23 with no file under `deploy/aws/expected/` edited.
- A gateway host's public folder holds three files, not two: the given
  `as-ca.pem` is written there, because that is the path the gateways' units
  name. The spec's criterion said two; corrected in the spec.
- The link's private key is named `link.key`, so the rehearsal's search for
  secrets, which goes by a file's name, takes it for one.
