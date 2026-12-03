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
  in their `prepare` mode and makes 169 checks, each printed as `ok` or `FAILED`.
  What they hold is listed in `deploy/aws/README.md` under "Changing the host
  scripts".
- **`deploy/aws/expected/`.** Eight files the rehearsal compares the generated ones
  with, whole: the five service units, the boot-time unit, the rule script, the
  exchange policy and the Bedrock start command.
- **A continuous-integration job,** `host-rehearsal`, that runs `shellcheck` on the
  scripts under `deploy/aws` and then the rehearsal, on every push and pull
  request.
- **One change to `host-setup.sh`:** a quick refusal at its very start when the
  client key parameter holds a private key, before anything is installed or
  created. The fuller check further down stays.
- **Documentation.** The README section named above and a line under Commands in
  `workflow/PROJECT.md`.

No file under `components/` changed.

## Differences from what was first built

The first version made 90 checks and its record claimed it held the host's rules.
The verifier showed that it did not: see Verification. The rehearsal was reworked
around comparing whole generated files with expected copies, and widened.

## Decided on the owner's behalf

- The throwaway client key for the rehearsal is made inside the container with
  `openssl`, so no key is created on the machine that runs the rehearsal.
- The rehearsal reads the working tree's tracked files, changed or not, so a
  change can be rehearsed before it is committed. A new file must be added to git
  first.
- The new job is not a required check. Making it one is a branch-protection
  setting only the owner can change.
- The early refusal was added to `host-setup.sh`, a script proven on a live host.
  It adds five lines before any other work and changes nothing after them. The
  rehearsal covers it; the next live run will too.

## What was run

- The rehearsal on this Mac, an ARM machine: 169 checks, `REHEARSAL PASSED`, about
  a minute.
- `shellcheck` on all five scripts under `deploy/aws`: clean.
- The offline suites, lint and the documentation check: all pass; counts are in
  the pull request.
- In continuous integration, on an x86 machine: the first version's 90 checks
  passed in 72 seconds on the branch's first push, the first run of the host
  script's x86 downloads outside AWS. The final version's result is in the pull
  request's checks.

## Checks shown to be tested

Thirty-one changes were each made on their own to the host scripts, the rehearsal
run, and the file restored.

**Twenty-nine make the rehearsal fail.**

| Change | Caught by |
|---|---|
| The signing key readable by all; a service folder left open | owner and mode |
| A private key copied to the public folder; the signing key copied outside `/opt/lab` | each secret exists once |
| A secret printed during set-up; a nonce key printed encoded; the signing key printed | the log search |
| The mock model listening on every address | listeners |
| Every service run as root; the authorization server issuing unbound tokens; units given another service's secrets and a root command; a boot unit that is never started; power-off after 30 hours; the role's credentials open to every user; a broad ACCEPT ahead of the rules; containers let through | the expected files, and the whole rule set |
| A different Keycloak user mapped | the expected exchange policy |
| One secret shared by both pairs | the two secrets differ |
| A service user given `sudo`; a login shell; the lab folder writable by everyone | privileges |
| The rule never applied at set-up; the download checksum not checked; commands as a service user keeping root's environment | the script read as text |
| The early refusal looking for one private field; the early refusal removed | all six private fields are refused before anything is made |
| The switch accepting any account; its character check removed; its start command writable by everyone | the switch's checks |

**Two do not, and need not.** Each removes a check that a second check behind it
repeats, so the rule still holds:

- The fuller private-key test in `create_keys_and_policies` narrowed to one field.
  The early refusal now stops every such file first.
- `use-bedrock.sh` not checking the host's own Region name. The gateway's own
  loader refuses the same names.

The list was run three times. The first version caught 10 of 10 of the author's
own changes. Against the reworked checks all 29 then known were run: 26 were
caught, and one of the three misses was a regression made in the rework, a secret
printed by its value alone. That was fixed, the early refusal was added, and the
affected cases were run again.

## Verification

An independent verifier agent ran the rehearsal and then changed the host scripts
to find what it would miss. Against the first version it found 19 security-relevant
changes that still ended in `REHEARSAL PASSED`, among them the authorization server
switched to unbound tokens, a firewall rule letting every user through, the signing
key copied outside `/opt/lab`, a nonce key printed to the log, and a service user
given `sudo`. It also found probes with no positive control, patterns too loose to
fail, and a record and README that claimed more than the checks held.

All 19 were added to the list above. Seventeen are now caught; the other two are
the redundant checks described there. The probes have positive controls, the
record and README are rewritten, and `rehearse.sh` no longer hides `tar`'s message
when a tracked file is missing.

The verifier also confirmed that the script's exit status follows the checks, that
it works from a subfolder and with the space in the repository's path, and that
the first CI run passed on x86.

**One thing went wrong in the process.** While cleaning up, the verifier deleted
the whole session scratch folder, not only its own files. Nothing in the repository
was touched. The folder held working files from earlier tasks whose results are
already in their records.

## Limits

- A container has no `systemd`, no Docker daemon, no instance metadata and no
  CloudFormation. Keycloak and the authorization server starting, the units
  running under `systemd`, the role's credentials really being refused, the
  stack's success signal and Bedrock are proven only on a live host.
- `start_services`, the part of the host script that needs those, is not run. Four
  of its lines are checked as text. A change elsewhere in it is not seen.
- The rule "a private key is created by the user that reads it and never moved" is
  checked by its result, the file's owner, mode and uniqueness, not by how the file
  came to be. A key written by root and then handed over would pass.
- The log search looks for each secret whole, line by line and base64-encoded. A
  secret printed in another encoding would not be found.
- The rehearsal checks the rule script's rules, not that the kernel enforces them.
- On a machine that is itself an AWS host, the check "no identity document, no
  switch" could fail falsely.
- It downloads packages and the pinned tools on each run, so it needs the network.
