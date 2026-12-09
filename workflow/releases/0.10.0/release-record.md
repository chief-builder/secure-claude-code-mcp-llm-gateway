# Release record: 0.10.0

What was decided, what proved this release, and how to undo it.

Status: shipped 2026-12-09

**Scope.** Approved by the owner on 2026-12-09. One task shipped,
`broker-interactive-session`, with the demo page, the slide deck and the
documentation corrections that came with them, and the explainer video brought up
to date. The release was first planned with four more tasks; the owner cut it
down the same day to what was already on `main`. The four moved to 0.11.0 with
token refresh, which grew into two tasks when it was shaped
([decision 0005](../../decisions/0005-sessions-renewed-with-a-key-bound-keycloak-refresh-token.md)):
`broker-token-refresh`, `bedrock-rejected-reason`, `signer-invalid-json-close`
and `hardware-proof-nonblocking`. One fix was added by the release's own checks,
below.

**Verification.** On 2026-12-09, on commit `9478df6`: `main` after pull request
81, plus the fix below and the version number. The release commit adds the
changelog, this record, a pitfall line in `workflow/PROJECT.md`, and two answers
to the verifier: the example route file's limit and a README passage. No code.

- **Found by these checks and fixed.** Two of the three offline checks with the
  installed Claude Code failed: `manual_claude_check.py` with no option and with
  `--bedrock-mcp` ended with "check incomplete", and the gateway logged
  `bedrock_request_rejected`. Since `broker-interactive-session` the broker's
  text-only profile asks for 10,000 output tokens, and the checks' stand-in
  route still allowed 128. The route fixture now takes the limit, 128 unless
  told, and the check passes 10,000 (commit `c74e5a9`). Nothing a lab runs was
  affected: the checks are not in continuous integration, which has no Claude
  Code, and that task did not run them. A pitfall line now says when to.
- The three offline checks with the installed Claude Code 2.1.337, after the
  fix: the text-only profile printed `MOCK_OK`; the MCP check printed
  `MOCK_TOOL_OK`; the MCP check with the Bedrock adapter and a stand-in for
  Bedrock printed `BEDROCK_TOOL_OK`. The same Claude Code version as at the
  last release.
- Offline, locally (Python 3.14.7): mock model 27 passed; mock tool server 28
  passed; sign-in 34 passed and 13 skipped (need Keycloak); authorization
  server 251 passed; gateway 578 passed; broker 175 passed and 15 skipped (need
  the hardware signer); tools 185 passed. Lint, `shellcheck` on the AWS scripts
  and the documentation check pass. No test is marked as expected to fail.
- The property tests' deliberate changes to the code: 210 mutants, 210 caught.
  The model checking list: 12 mutants, 12 caught.
- Every model, in the pinned Docker image: 51 checks, 51 as expected.
- The host rehearsal, `bash deploy/aws/rehearse.sh`, in a local container:
  `REHEARSAL PASSED`. Run before the fix, which does not touch what it runs.
- Secure Enclave signer, built from this commit's source to a path outside the
  repository: the broker suite ran all its tests, 190 passed and none skipped,
  the 15 hardware tests against the real Secure Enclave.
- With Keycloak running in the live lab below, the sign-in suite ran all its
  tests: 47 passed, none skipped.
- On Linux with Python 3.12: the broker and gateway suites were run in a
  `python:3.12-slim` container in the task, and continuous integration runs
  every suite on 3.12 and 3.14. Not run again in a container for this commit;
  the fix changes a test fixture and a check that continuous integration does
  not run.
- **The headline, a session a person types in,** was proven in its task
  ([record](broker-interactive-session/outcome.md)): locally on 2026-12-07
  with the real Claude Code on a pseudo-terminal, and on AWS on 2026-12-08 with
  a real model for both users, the host created from `main` at `32b670c`. No
  commit since then changes the broker or the gateway. It was not run again
  for this release.
- The explainer video was compared frame by frame with the one in 0.9.0: the
  same length and sound track, and one visible change, the closing credits'
  "Also true" line.
- An independent verifier tried to refute the fix. It confirmed the cause by
  running the checks with the route's limit at 128 and at 9,999, which fail,
  and at 10,000, which passes; Claude Code asks for exactly 10,000 on every
  request. It confirmed that no existing test changed meaning. Three findings,
  none in the changed code:
  1. The example route file allowed 128, so a route made from it refused every
     request from the broker's text-only profile. Fixed: the example allows
     10,000 and the gateway's README says why.
  2. Nothing automated would notice the same mistake again, and the 10,000 is
     written in two places. Accepted for now and filed in the debt register;
     the new pitfall line is the guard until then.
  3. The gateway's README said the offline check has two modes; it has three.
     Fixed, with the third mode's expected output.
- Not verified for this release: an interactive session on the release commit
  itself, by hand or by script; the AWS host at the release commit, which was
  not created again (its template and set-up script are unchanged, and the
  rehearsal passed); any model other than Claude Haiku 4.5; and the items the
  task's record lists as not checked. The two checks deferred from 0.2.0, and
  the local-lab half of the third, remain deferred.

**Upgrade path.** From 0.9.0, exercised on 2026-12-09 in a throwaway clone under
the home folder, with its own lab folder (`LAB_HOME`).

- Checked out `v0.9.0`, installed with `uv sync --locked`, and ran its suites:
  27; 28; 34 and 13 skipped; 251; gateway 575 and 1 skipped; broker 161 and 15
  skipped; tools 185.
- Still on `v0.9.0`, created a lab with its quickstart set-up block and its MCP
  set-up block, pasted into an interactive shell.
- Switched in place to commit `9478df6` and ran `uv sync --locked`. It changed
  the project's own version and nothing else. Then all six suites and the tools
  tests: 27; 28; 34 and 13 skipped; 251; gateway 577 and 1 skipped; broker 175
  and 15 skipped; tools 185. The clone runs the Python that `uv` installs; the
  one skipped test is a depth test that says so.
- **A lab created under 0.9.0 keeps working.** With that lab's keys,
  certificates and policies and the services run under 0.10.0, Keycloak started
  from 0.10.0's realm file, and the broker in MCP mode with `--secure-signer`:
  it ended with `MCP tools: mcp__lab__lab_echo` and `MOCK_TOOL_OK`, exit code
  0, twice. The first of the two used a sign-in the browser still held; for the
  second the owner logged out and typed the sign-in as `synthetic-employee`.
  Each time the authorization server logged two successful exchanges, the
  model gateway two `invocation_succeeded`, and the MCP gateway `discovered`,
  `tools_listed` and `tool_called` under `synthetic-gateway-subject-01`. No
  traceback in any log.
- One attempt before those two ended with `session_failed` straight after the
  signer was chosen, before any sign-in was logged. The owner had not signed
  in. Its log was overwritten by the next run, so the cause was not read; the
  sign-in page has been missed on a first attempt before.
- The quickstart, the Keycloak files, the AWS template, the host's set-up
  script, the mock model, the mock tool server, the authorization server and
  the Secure Enclave signer's source are identical in the two versions. No
  dependency changed.

Nothing that worked in the lab under 0.9.0 stops working. What changes on
purpose, all in the changelog:

- The broker's `--text-only` profile asks for 10,000 output tokens, where it
  asked for 128. Intended by `broker-interactive-session`.
- A Bedrock route may allow up to 10,000 output tokens, and `use-bedrock.sh`
  writes one that does. A route file written by 0.9.0's script allows 128 and
  refuses the new profile's requests, so on an AWS host kept from 0.9.0 the
  script is run again. This was not exercised: no host from 0.9.0 exists.
- The broker has a new option, `--interactive`. Without it the broker behaves
  as before.

**Rollback plan.** Nothing is deployed, so a rollback is removing the tag and
the GitHub release. A user who hits a problem can return to `v0.9.0` with
`git checkout v0.9.0` and `uv sync --locked`. A lab folder made under 0.10.0
works there too: no file a lab holds changed format; this direction was not
exercised. A routes file that allows 10,000 output tokens is refused by 0.9.0,
so on the AWS host a rollback of the gateway also means running that version's
`use-bedrock.sh` again. The signal would be a documented command that fails
after the update, a fixed-prompt run that worked under 0.9.0 and fails under
0.10.0 for a reason the changelog does not give, an interactive session that
leaves a process or an unusable terminal behind, or a secret found in the
tagged history. For a defect, the normal course is a fix and a new release.

**Ship.** The owner approved the ship on 2026-12-09. Commit `666ed4f` on
`main`, the merge of the release pull request (82), was tagged `v0.10.0` after
continuous integration passed on it (all six jobs), and the GitHub release was
published with the 0.10.0 changelog section, its links pointed at the tag. The
pull request's own twelve checks passed before the merge. Its content is the
verified commit `9478df6` plus the changelog, this record, the pitfall line and
the two answers to the verifier. Nothing is deployed.

**Hygiene pass, after the ship.** The roadmap's one row for this release reads
shipped. The five accepted decisions were listed. The one this release came
near, MCP through the broker with its own tokens, still describes the code: an
interactive session uses the same local listener, secret and relay. Decision
0005, written during this release, describes 0.11.0's plan and no code yet. The
capability map already carried this release's line, done, and the two planned
lines for token refresh. The pitfalls in `workflow/PROJECT.md` were read; this
release added three and none is out of date. Nothing was dropped from the
backlog or the debt register; the release added one debt line, for the output
limit written in two places. The task's `notes.md` is kept, not deleted: its
outcome cites it for the list of 17 behaviours that were broken on purpose,
which the project's rules ask a task to keep. No task branch remains.

Not done by this pass: the roadmap still shows 0.10.0 as the current release.
Making 0.11.0 current is release planning, and its five tasks are already
chosen and listed under "Next release".

## Next action

None. The release is shipped. Next is planning 0.11.0, whose tasks are chosen:
`signer-keycloak-endpoint` first, then `broker-token-refresh`.
