# Notes: host-setup-by-role

Next action: unit 5 — weaken each new check and see a rehearsal check fail.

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
- The gateway role is never rehearsed alone: its container is always given the
  identity container's real public pieces, so units 3 and 4 are one run. The
  link key's limits are probed there with a throwaway key put in the real one's
  place under the same options, because the real private key is on the other
  container and must stay there.
- A second, fuller reading of `AS_CA` with openssl after the packages are
  installed was written and taken out again: nothing in the rehearsal could
  show it working without first installing everything. What remains is the
  check of its form and outline before anything is made; a certificate
  authority that passes it and is still unusable stops a gateway at start, and
  set-up fails waiting for it.
- A gateway that has just failed to fetch the keys waits five seconds before
  it tries again, and keeps fetched keys for 60 seconds. The rehearsal waits 6
  seconds after the tunnel comes up and 65 after it goes down.
- On a Docker network of its own a container has Docker's name service
  listening at `127.0.0.11`; the listener check leaves that address out.

## Runs

- 2026-12-23, this Mac: `bash deploy/aws/rehearse.sh`, whole: 1,333 checks
  passed, none failed, 12 minutes 58 seconds. The plan said about seven.
