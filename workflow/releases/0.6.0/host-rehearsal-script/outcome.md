# Outcome: host-rehearsal-script

Date: 2026-12-03
Playbook: feature
Release: 0.6.0 · Roadmap line: host-rehearsal-script · Capability: Hosted identity services

This task was small enough that this record is its only artifact. The owner
approved its scope on 2026-12-03 when choosing where the rehearsal runs: by hand
and in continuous integration.

## Why

`deploy/aws/host-setup.sh` decides who on the AWS host can read which key, what
listens where, and who can reach the AWS role's credentials. No test held those
rules. In 0.5.0 they were checked by container rehearsals written fresh each time,
in a scratch folder, and on live hosts. A later change to the script could break a
rule and nothing would say so until the next live run, if then.

## What was built

- **`deploy/aws/rehearse.sh`.** Sends the repository's tracked files into an
  `amazonlinux:2023` container on standard input, so no folder is shared with
  Docker, and runs the checks there as root. It needs Docker and git, uses no AWS,
  and leaves nothing behind.
- **`deploy/aws/rehearse-checks.sh`.** Runs `host-setup.sh` and `use-bedrock.sh`
  in their `prepare` mode and makes 90 checks, each printed as `ok` or `FAILED`:
  - set-up stops when the client key parameter holds a private key;
  - neither shared secret and no private key text appears in the set-up log;
  - every key, secret and policy file is mode 600 and owned by its service's user,
    and each service's folder is mode 700;
  - no certificate authority's private key is left behind;
  - none of the 25 pairs of service user and another's folder can be listed; no
    service user can write to the repository or the public folder, or use `sudo`;
  - the public folder holds exactly the four certificate-authority files;
  - the two shared secrets pair up and differ; the policies name the synthetic
    user only;
  - each unit names its own user and forbids new privileges; four services,
    started from their units' commands, answer on `127.0.0.1` only, each port held
    by the right user;
  - the rule script gives three rules in order, adds nothing when run again,
    covers containers, and restores everything after the rules are flushed; a
    boot-time unit runs it and schedules the power-off;
  - the switch to Bedrock refuses a missing identity, a malformed model, a made-up
    account and a made-up Region without leaving a file, and for the documented
    case writes an owner-only routes file with which the gateway starts.
- **A continuous-integration job,** `host-rehearsal`, that runs `shellcheck` on the
  scripts under `deploy/aws` and then the rehearsal, on every push and pull
  request.
- **Documentation.** A section "Changing the host scripts" in `deploy/aws/README.md`
  and a line under Commands in `workflow/PROJECT.md`.

No file under `components/` changed, and neither host script changed.

## Decided on the owner's behalf

- The throwaway client key for the rehearsal is made inside the container with
  `openssl`, so no key is created on the machine that runs the rehearsal.
- The rehearsal reads the working tree's tracked files, changed or not, so a
  change can be rehearsed before it is committed. A new file must be added to git
  first.
- The new job is not a required check. Making it one is a branch-protection
  setting only the owner can change.

## What was run

- The rehearsal on this Mac, an ARM machine: 90 checks, `REHEARSAL PASSED`, about
  50 seconds.
- `shellcheck` on all five scripts under `deploy/aws`: clean.
- The offline suites, lint and the documentation check: see the pull request.
- In continuous integration, on an x86 machine: see the pull request. This is the
  first run of the host script's x86 downloads outside AWS.

## Checks shown to be tested

Ten changes were each made on their own to the host scripts, the rehearsal run,
and the file restored. All ten made the rehearsal fail.

| Change | First check that failed |
|---|---|
| The signing key made readable by all | the file's owner and mode |
| A private key copied to the public folder | the file's owner and mode |
| A service folder left open | the folder is closed to others |
| The mock model listening on every address | listeners are exactly four, all on `127.0.0.1` |
| Every service run as root | each unit runs as its own user |
| The role's credentials open to every user | three rules, in order |
| A secret printed during set-up | the shared secret is not in the log |
| A private client key accepted | set-up stops for a private key |
| One secret shared by both pairs | the two secrets are different |
| The switch accepting any account | a made-up account is refused |

## Limits

- A container has no `systemd`, no Docker daemon, no instance metadata and no
  CloudFormation. Keycloak and the authorization server starting, the units
  running under `systemd`, the role's credentials really being refused, the
  stack's success signal and Bedrock are proven only on a live host. The rehearsal
  says so at the end of its output.
- The rehearsal checks the rule script's rules, not that the kernel enforces them
  for a given user.
- It downloads packages and the pinned tools on each run, so it needs the network
  and fails if a download is unavailable.
