# Release record: 0.16.0

What was decided, what proved this release, and how to undo it.

Status: shipped 2026-12-14

**Scope.** The six tasks the release was planned with on 2026-12-14 are all
closed, and nothing slipped. The owner asked for the release on 2026-12-14, with
this list in front of them.

| Task | How it ended | Pull request |
|---|---|---|
| `readme-plain-language` | shipped | 120 |
| `aws-guide-plain-language` | shipped | 122 |
| `shape-separate-hosts` | decided: [decision 0007](../../decisions/0007-two-aws-hosts-joined-by-one-tunnel.md); builds nothing | 123 |
| `sdk-error-category` | fixed | 124 |
| `keycloak-live-tests-cold-start` | closed as not reproduced, no code change | 125 |
| `aws-script-arguments` | fixed | 126 |

**Verification.** On 2026-12-14, on `main` at `cb9b193` (the merge of pull
request 126). The release branch adds this record, the changelog and the version
number, corrects one status line in a task's outcome page, and changes no code.

Since 0.15.0 the code outside tests changed in three files:
`components/gateway/bedrock.py` (the category in one log line),
`deploy/aws/host-setup.sh` and `deploy/aws/use-bedrock.sh` (both refuse a word
they do not know). No dependency changed.

- Offline, locally (Python 3.14.7), at `cb9b193`: mock model 27 passed; mock
  tool server 33; sign-in 143 passed and 23 skipped (need Keycloak);
  authorization server 275 passed and 16 skipped (Windows only); gateway 660;
  broker 293 passed and 64 skipped (49 need a hardware signer, 15 Windows
  only); tools 185. Lint, `shellcheck` and the documentation check pass.
- The three offline checks with the installed Claude Code 2.1.337, at
  `cb9b193`: the first printed `Offline Claude Code adapter check passed`, the
  others `MOCK_TOOL_OK` and `BEDROCK_TOOL_OK`.
- The host rehearsal in a container, on the head of pull request 126, whose
  files are those of `cb9b193`: passed for one Mac and for two, 325 and 366
  checks, none failed. Eight of them are new and failed before the fix.
- The property tests' list of deliberate mistakes, whole, on the head of pull
  request 124; `bedrock.py` and every other file the list names are unchanged
  since: 261 of 261 caught.
- The sign-in suite with Keycloak running, started fresh each time from this
  version's files with throwaway certificates, during
  `keycloak-live-tests-cold-start`: 166 passed and none skipped, four times.
  Nothing under `components/oauth-lab` changed in this release.
- Continuous integration passed on each of the four pull requests of
  2026-12-14 (sixteen lines each), the Windows jobs among them.
- The two fixes each had an independent verifier pass, answered in their
  records: [`sdk-error-category`](sdk-error-category/outcome.md) (four caveats)
  and [`aws-script-arguments`](aws-script-arguments/outcome.md) (three
  findings, one of them fixed in code). The documentation tasks, the decision
  and the release branch had none: they change no code. The AWS guide's rewrite
  had a verifier compare its meaning before and after, in pull request 122.
- Not verified for this release: anything on AWS. No host was created, so the
  two changed scripts ran only in the rehearsal's container, and the corrected
  log line was produced by the AWS library handed a refusal, not by Bedrock.
  The hardware signer tests (49; nothing under `components/broker` changed
  since 0.15.0). Linux with Python 3.12 in a local container (continuous
  integration runs that version on Linux). The models (TLA+) and their list of
  deliberate mistakes (no file a model describes changed). A Windows laptop.
  The two checks deferred from 0.2.0.

**Upgrade path.** From 0.15.0, read from the difference between the two
versions and from the suites, not exercised in a lab made under 0.15.0.

- `pyproject.toml` and `uv.lock` apart from the version, both signing helpers'
  sources, the AWS template, the Windows guide, `docs/quickstart.md`, and all of
  `components/broker`, `components/oauth-as`, `components/oauth-lab`,
  `components/mock-llm` and `components/mock-mcp` are the same in `v0.15.0` and
  `cb9b193`. No rebuild, no new install, no changed command.
- The gateway answers every request as before. One log line differs: a refusal
  from Bedrock that the AWS library knows by name is logged with
  `category=ClientError` where it said `category=UnexpectedError`. Anyone who
  searches the gateway's log for the old word to find such refusals must search
  for the new one.
- The two host scripts accept every call the guide and the template make. A
  call that was a mistake before and ran anyway is now refused with a usage
  line: `host-setup.sh` with any word but `prepare`, the word `all` among them,
  and `use-bedrock.sh` with `prepare` or `tool-use` out of place or a word
  starting with `-`.
- Nothing a lab folder holds changed its form.

**Rollback plan.** Nothing is deployed, so a rollback is removing the tag and
the GitHub release. A user who hits a problem returns to `v0.15.0` with
`git checkout v0.15.0` and `uv sync --locked`; the lab folder needs nothing.
This direction was not exercised. The signal would be a run that behaves
differently from 0.15.0 for a reason the changelog does not give, an AWS host
whose set-up stops at the usage line when started by the template, or a secret
or a local detail found in the tagged history. For a defect, the normal course
is a fix and a new release.

**Ship.** The owner approved the ship on 2026-12-14, without a run on AWS. The
release pull request (127) was merged after its sixteen checks passed; its head
was `2657a18`. The merge commit `2d6409e` on `main`, whose files are exactly
that head's, was tagged `v0.16.0` after continuous integration passed on it
(all eight jobs), and the GitHub release was published with the 0.16.0
changelog section, its links pointed at the tag. Nothing is deployed.

**Hygiene pass, after the ship.** The roadmap's six rows for this release read
shipped, or closed as not reproduced for the one task that changed no code. The
seven accepted decisions were listed; the two this release's area touches still
describe what is there: 0001 (one AWS host first, then split) carries a dated
pointer to 0007, and 0007 (two hosts joined by one tunnel) is decided and not
yet built, as the capability map says with the word planned.
`workflow/PROJECT.md` gained one pitfall in this pass, on the rehearsal's
`refuse` helper, and had another reworded in the release, on a freshly started
Keycloak; none was dropped. The backlog gained three lines in the release (the
category and the status of an AWS library error being chosen by different
rules; a misspelt word to `use-bedrock.sh`, an accepted risk; and the three
tasks that build separate hosts, under the next release) and lost the two lines
on separate hosts that the decision replaced or untied; this pass dropped none.
No task folder had working notes left: each record is an outcome page, and all
three status lines are true. The branches of the four tasks and of the release
are deleted.

Not done by this pass: the roadmap still shows 0.16.0 as the current release.
Choosing the next release's tasks is release planning; the tentative lines
there start with the three tasks that build separate hosts.

## Next action

None. The release is shipped. Next is planning the release after it.
