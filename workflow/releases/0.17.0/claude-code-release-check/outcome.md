# Outcome: claude-code-release-check

Status: merged on 2026-12-14 (pull request 130). A run started by hand on `main`
passed, and so did the first scheduled run, on 2026-12-15.

## What was built

One workflow file, [`claude-code.yml`](../../../../.github/workflows/claude-code.yml).
Every day, on every push to a branch of this repository, and when started by
hand, a job on GitHub's Linux machine installs the newest Claude Code from npm
and runs the three offline checks of
`components/gateway/manual_claude_check.py`, each as its own step. The version
and each check's result go to the run's summary page. It uses no account and no
secret, has read-only access to the repository, and is not one of the checks
`main` requires. No component code changed.

## What was run, all on 2026-12-14

| What | Run | Result |
|---|---|---|
| Trial before the spec: install and three checks, Linux | 49462806873 | passed, Claude Code 2.1.347 |
| The same on Windows | 49462806873 | all three stopped at `os.O_NOFOLLOW`: the checks start the gateway, which does not run on Windows |
| The three checks on the owner's Mac | by hand | passed, Claude Code 2.1.337 |
| The new workflow on the task branch | 49463398078 | passed, 2.1.347 |
| The same after the verifier's fixes | 49464206134 | passed, 2.1.347; the package cache is off and npm ran the install script |

## Proof that the job can fail

Two throwaway branches, each with one line of the broker changed, both deleted.

| Change | Run | Text-only | MCP | MCP with Bedrock adapter |
|---|---|---|---|---|
| The option `stream-json` passed to Claude Code misspelt | 49463457057 | passed | failed | failed |
| The broker reads another name where Claude Code's report says `init`, as if the report's format had changed | 49464209378 | passed | failed | failed |

The text-only check passes in both because it does not use the report. The
first trial shows that a Claude Code that refuses an option turns the job red;
the second, asked for by the verifier's finding, shows that a report the broker
can no longer read does too.

## The verifier's findings and their answers

1. **The root README still said CI does not run Claude Code.** Fixed: the
   sentence now names the job and what it covers.
2. **The job shared GitHub's package cache with the required test job and
   could be the one to write it**, after a downloaded program had run as the
   same user. Fixed: the job uses no cache (`enable-cache: false`), seen in the
   log of run 49464206134.
3. **"Three fixed prompts" and "both gateways" were not exact.** Fixed in
   `docs/limitations.md`: three checks, two prompts; the text-only check goes
   through the model gateway only.
4. **"On every push" is true only for branches of this repository.** A pull
   request from a fork gets no run. Said in the gateway's page. Accepted: the
   project has one contributor, and running a fork's code is not wanted here.
5. **The task was not finished by its own plan.** True when the verifier
   looked; this page, the plan's statuses and the roadmap row are that work.
6. **Dates disagreed** (the runs are stamped 2026-12-15 in GitHub's clock,
   which was the evening of 2026-12-14 on the owner's Mac). The pages now say
   2026-12-14 throughout.
7. **npm did not run Claude Code's install script**, so the job may have tested
   another start path than a person's install. Fixed: the script is allowed by
   name.
8. **The first trial proved less than it seemed**: Claude Code refused the
   misspelt option, which does not show a changed report being noticed. Answered
   by the second trial above.
9. **"GitHub emails the owner when a scheduled run fails" is unproven.** It
   depends on the owner's notification settings and on who last changed the
   schedule. It is in the spec only, on no page, and stays unproven until a
   scheduled run fails. The owner can look at the Actions page at any time.
10. **"Every day" is best effort.** `docs/limitations.md` now says GitHub can
    delay or skip a run and that nothing turns red when the schedule stops.

## What a Claude Code release could break that the job does not notice

Accepted, and on the backlog as `claude-code-check-blind-spots`:

- an option that stops being honoured without being refused
  (`--setting-sources ""`, `--strict-mcp-config`, `--disable-slash-commands`,
  `--no-session-persistence`): GitHub's machine has a clean home folder with
  nothing for them to keep out;
- the variables that turn Claude Code's own traffic off: nothing in the job
  watches for a connection to the internet;
- a built-in tool offered in MCP mode with the mock model (the check with the
  Bedrock adapter would notice);
- the text of the text-only reply, which that check does not compare;
- npm no longer receiving new releases: the job would stay green on an old
  version, and only the summary page's version line would show it.

An interactive session and Windows are not covered either; they were left out
on purpose and have their own backlog lines.

## Decided on the owner's behalf

- The job uses no package cache, at the cost of a few seconds a run.
- npm runs Claude Code's install script in the job.
- No diagram was added under `docs/concepts/` at first, on the reasoning that a
  job running existing checks is not a concept of the lab. The owner disagreed
  on 2026-12-15: checking the lab against software it does not control is a
  step in showing the system is resilient, and deserves its explanation. Added:
  [A new Claude Code release, checked every day](../../../../docs/concepts/claude-code-release-check.md).
- No plan approval was asked for: no check of a token, a proof or a key changed.

## After the merge

- Run 49467184137, started by hand on `main` (`gh workflow run claude-code.yml`),
  passed all three checks with Claude Code 2.1.347. So did run 49467182205,
  which the merge's own push started.
- The first scheduled run, 49488121399, started at 07:27 UTC on 2026-12-15, ten
  minutes after the time set (07:17), and passed all three checks with Claude
  Code 2.1.347. Later ones are on the Actions page, workflow "Claude Code",
  with the event `schedule`.
