# Spec: bedrock-stop-sequence-live

Date: 2026-12-03
Playbook: feature (small: intent, spec and plan are this one page)
Release: 0.5.0 · Roadmap line: bedrock-stop-sequence-live · Capability: Gateway and inference
Status: **approved** (2026-12-03)

## Intent

**Problem.** A caller can give the model stop sequences: strings at which it must
stop writing. When one matches, the reply says so and names the string. The
gateway's Bedrock adapter does this by asking Bedrock's Converse API for an extra
field and copying it into the reply. Only offline tests cover that, against a
stand-in written from the documentation. Whether live Bedrock returns the field in
the form the adapter expects has never been seen. The root README has listed this
as a known limitation since release 0.1.0.

**Why now.** It is the last task of 0.5.0, and `aws-single-host` now provides a
host with a Bedrock role in ten minutes.

**Success looks like.** One documented command, run from the Mac against the
gateway on AWS with the Bedrock backend, prints that a stop sequence matched and
which one, for an ordinary reply and for a streamed one. The limitation is removed
from the README, or rewritten to say exactly what live Bedrock does differently.

## Behavior

1. **The probe gains one check.** `components/gateway/lab_invoke.py` gets an
   option, `--stop-sequence-check`. With it, after the usual sign-in and token
   exchange, the probe sends one request twice, once plain and once streamed:
   "count from 1 to 10", with the stop sequence `5`, to the model alias
   `lab-claude-text`. It passes only if both replies have the stop reason
   `stop_sequence` and name `5` as the matched sequence, and the text stops before
   it. It prints `stop_sequence_check_succeeded`, or `stop_sequence_check_failed`
   with what each reply said, and exits with code 0 or 1. Without the option the
   probe does what it does today.
2. **The AWS host can be switched to Bedrock.** A new script,
   `deploy/aws/use-bedrock.sh`, is run on the host by its administrator. Given a
   Region and a model, it writes the gateway's routes file as the gateway's user,
   changes that one service to start with `--backend bedrock`, restarts it and
   waits for its health check. Nothing else on the host changes. The procedure in
   `deploy/aws/README.md` gains a section with the command.
3. **The outcome decides the README.** If the check passes, the limitation "Matched
   stop sequences are untested against live Bedrock" is removed and the record
   says what was seen. If it fails, the adapter is not changed in this task: the
   record and the README say exactly what Bedrock returned, and a fix is filed.

**Also done on this host, because it is the next one** (from the backlog line
filed by `aws-single-host`): restart the host once, at the end, and check that the
rule keeping the AWS role to the gateway's user and the 3-hour power-off are both
back. This is the boot-time unit added after that task's live run.

## Scope

`lab_invoke.py` and a test of the new check; `deploy/aws/use-bedrock.sh`; the two
READMEs; the root README's Known limitations; a live run; the record.

## Non-goals

- Any change to the Bedrock adapter, the gateway's checks, or the template.
- Tool use, images or anything else the adapter does not do.
- The other items on the next-host backlog line: port 22 from a second address
  (there is one address to test from), the address-change command, and tags on two
  resources. They stay in the backlog.
- A tunnel-only SSH key, and a tighter policy for the lab's AWS user.

## How it will be done

| # | Unit | Check |
|---|------|-------|
| 1 | `--stop-sequence-check` in the probe, with a test that feeds it replies that match, replies that do not, and a stream that ends early | the test passes; each of the check's conditions is removed in turn and a test fails |
| 2 | `deploy/aws/use-bedrock.sh` and its README section | `shellcheck`; documentation check; a rehearsal in a container of what needs no AWS (the routes file is written as the gateway's user, owner-only, and the gateway accepts it) |
| 3 | Live run. The owner re-activates the lab's AWS key and runs the create and delete scripts. Claude runs the SSH side, as approved for `aws-single-host`: tunnels, the switch to Bedrock, the probe, the restart check | the probe's output; the gateway's log on the host; the firewall rules and power-off after the restart; the nothing-left check |
| 4 | README limitation updated to match what was seen; record; roadmap; pull request | documentation check; every CI line read |

**Who runs what.** As in `aws-single-host`: the owner runs every `aws` command.
Claude builds the owner's scripts by matching each documented block's text, not its
position, and runs no block that contains an `aws` command.

**Model.** Claude Haiku 4.5 through the `us.` inference profile in `us-east-1`,
which the 0.2.0 run used and the template's example names. If the account can no
longer call it, the run stops and the owner chooses another.

**Cost.** One host for about an hour, about 5 cents, and a handful of Bedrock
requests of a few dozen tokens each, well under a cent. Ceiling: $5, as before.

## Acceptance criteria

- [ ] Offline: the new check's test passes and its conditions are shown to be
      tested; all suites, lint, `shellcheck` and the documentation check pass.
- [ ] Live: on a host created from the template, after `use-bedrock.sh`, the
      gateway's health check passes and the probe with `--stop-sequence-check`
      prints `stop_sequence_check_succeeded`, or the record shows exactly what
      Bedrock returned.
- [ ] Live: after one restart of the host, a service user other than the gateway's
      is still refused the role's credentials, the gateway's user is not, and a
      power-off is scheduled.
- [ ] The stack is deleted and the nothing-left check is empty.
- [ ] The root README's limitation matches what was seen.
- [ ] The record says what Bedrock calls were made and what the account was
      charged, as far as AWS shows it by then.

## Risks

- **The model words its answer differently.** If it writes the numbers as words,
  `5` never appears. The prompt asks for digits and commas only; if the reply ends
  normally the probe says so, and the prompt is adjusted once.
- **Model access.** Seen in 0.2.0. Early signal: the first request fails with an
  access error in the gateway's log.
- **The restart check breaks the session.** It is done last, after the probe.
