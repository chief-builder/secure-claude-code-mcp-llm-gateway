# Release record: 0.19.0

What was decided, what proved this release, and how to undo it.

Status: shipped on 2026-12-22

**Scope.** Fifteen tasks, all shipped; nothing slipped. The owner chose thirteen
of them and their order on 2026-12-19, from
[the review of the documentation](docs-and-videos-review/report.md), and added
the fourteenth, `lab-to-deployment-page`, on 2026-12-20. The fifteenth,
`videos-at-0.19.0`, is the owner's own work on the videos, merged on 2026-12-22
on the owner's word after this release was prepared. The owner has not yet
confirmed this final scope: it is put to them together with the ship approval.
The owner confirmed it on 2026-12-22, with the ship.

| Task | How it ended | Pull request |
|---|---|---|
| `docs-stale-facts` | shipped | 146 |
| `one-name-and-glossary` | shipped | 147 |
| `aws-guide-region-and-models` | shipped | 148 |
| `aws-guide-reorder` | shipped | 149 |
| `lab-big-picture` | shipped | 150 |
| `lab-to-deployment-page` | shipped | 151 |
| `docs-front-door` | shipped | 152 |
| `limitations-by-importance` | shipped | 153 |
| `threat-model-page` | shipped | 154 |
| `missing-concept-pages` | shipped | 155 |
| `component-pages-trimmed` | shipped | 156 |
| `messages-and-what-to-do` | shipped | 157 |
| `walkthroughs-today` | shipped | 158 |
| `changelog-dates` | shipped | 159 |
| `videos-at-0.19.0` | shipped | 161 |

Left out by the owner's choice on 2026-12-19, for a later release: the separate
hosts and the three backlog lines 0.18.0 left. The review's recommendations for
the videos were left out on that day too; the owner then did that work apart
from the plan, and it came in as the fifteenth task.

**Verification.** On 2026-12-20, on `main` at `f6d8b25` (the merge of pull request
159). The release branch adds this record, the changelog section, the version
number and one line of `workflow/PRODUCT.md`, and changes no code.

What changed since `v0.18.0`, by comparing the two (`git diff v0.18.0..f6d8b25`):
62 Markdown files, one comment in `deploy/aws/template.yaml`, and the test that
reads the AWS guide (`tools/tests/test_deploy_template.py`, 185 tests to 188).
No file under `components` other than pages, no script, no dependency, neither
signing helper's source and not Keycloak's realm.

Because of that, this release reran what is offline and quick, and carries the
rest from 0.18.0, whose code is the same.

Rerun for this release, all offline:

- The suites on the owner's Mac (Python 3.14.7), in the working copy at
  `f6d8b25`: mock model 36 passed; mock tool server 33; sign-in 161 (23 skipped,
  live Keycloak); authorization server 275 (16 skipped, Windows only); gateway
  837; broker 429 (66 skipped: 49 hardware, 17 Windows only); tools 188. Every
  count but the last is the one 0.18.0 recorded.
- Lint: passed. The docs check, with this record in place: 0 problems.
- Every code block of every current page was compared with `v0.18.0` by script,
  diagrams apart: 149 blocks then, 155 now. The blocks of the quickstart, the MCP
  guide and the guide for other addresses are the same text. What differs: the
  Mac helper's build command on its own page (run in its task, exit 0); two
  blocks of the AWS guide's step 2, which now build the model permissions from
  the Region in force and refuse a list without one; four new blocks for
  changing a running host's models; the broker's command for a real model on the
  Windows page; and one example log line.
- Continuous integration on `f6d8b25`: all nine lines passed. They are Linux with
  Python 3.12 and 3.14, the two Windows jobs with their two lists of deliberate
  mistakes, the host rehearsal, lint, the docs check, the secret scan, and the
  job that runs the three offline checks with the newest Claude Code.

Added on 2026-12-22, after pull request 161 (`videos-at-0.19.0`) was merged into
`main` as `55360de` and `main` was merged into the release branch. Compared with
`f6d8b25`, that pull request changes the two README files, the roadmap, adds 14
transcripts, the page of video facts and its outcome page, and deletes the seven
`.mp4` files; no code, test, script or command. Rerun on the release branch with
it in: the docs check (0 problems), lint (passed) and the tools suite (188
passed). The other six suites were not run again: nothing they read changed.
All 17 check lines of pull request 161 passed before its merge.

Done in the tasks and not repeated here:

- A verifier pass on each of the eight tasks that changed a procedure or made
  statements about the code (`docs-stale-facts`, both AWS guide tasks,
  `threat-model-page`, `missing-concept-pages`, `component-pages-trimmed`,
  `messages-and-what-to-do`, `walkthroughs-today`), answered in each outcome
  page. The other six were wording only and had none, as the project's rule
  allows. The release branch had none: it changes no code.
- The changed blocks of the AWS guide's step 2 pasted into an interactive zsh
  with a stand-in for the `aws` command, and each new test shown able to fail
  ([record](aws-guide-region-and-models/outcome.md)).
- The new pages and their diagrams looked at as GitHub draws them.

Carried from [0.18.0's record](../0.18.0/release-record.md), not run again,
because the code they prove is unchanged:

- The live lab run with the owner signing in at Keycloak, and the sign-in suite
  with Keycloak running.
- The broker's suite with the hardware tests on (the 41 a Mac can run).
- The whole main list of deliberate mistakes, 431 of 431 caught. None of the 19
  files that list names changed.
- The three offline checks with Claude Code on this Mac; CI's job above ran them
  on Linux.

Not verified for this release:

- Anything on AWS. The corrected Region blocks, a host outside `us-east-1`, and
  the new step for changing a running host's models were never run there. The
  fault they correct was found by reading and was not shown on a host.
- A Windows laptop: the page's new command for a real model is the one run on
  2026-12-13, and was not run again. CI's Windows jobs passed.
- The advice on `docs/messages.md`: read from the code and checked by a
  verifier, but no failure was caused to try it.
- `docs/from-lab-to-deployment.md`: advice; nothing it says about a larger
  deployment was built or run.
- How `CHANGELOG.md` and `CHANGELOG-archive.md` look on GitHub.
- The videos: none was watched for this release, so that each transcript matches
  its video, and that the page of video facts is right beyond the two counts
  its task compared, rests on the owner's work. The site they play on is a
  separate repository; its 15 linked addresses answered on 2026-12-22.
- Everything 0.18.0's record lists as not verified, GitHub's real server on
  `main`, the second user in a live run, the TLA+ models and the two checks
  deferred from 0.2.0 among them.

**Upgrade path.** From 0.18.0, shown by comparison and not by a run. Nothing that
a lab reads differs: no code, no dependency (`uv.lock` changes only the
project's own version), no file format of the lab folder, and no command of the
quickstart, the MCP guide or the guide for other addresses. A lab folder made
with 0.18.0 is used as it is, and a signing helper built under 0.18.0 needs no
rebuild. No compatibility break.

What someone might notice: the videos are no longer files under `docs/media`,
so a saved link to one of them no longer works, and the pages link to the site
instead; the AWS guide is five pages where it was one, so a
saved link to one of its sections may point at the wrong page; and step 2's
block for the model permissions is different text, which matters to someone who
kept a copy of the blocks.

**Rollback plan.** Nothing is deployed, so a rollback is removing the tag and the
GitHub release. A user returns to `v0.18.0` with `git checkout v0.18.0` and
`uv sync --locked`; the lab folder needs nothing, since no code differs. The
signal would be a page that sends a reader to do something harmful, such as an
AWS block that gives a role more than it should, or a secret or local detail
found in the tagged history. For a wrong statement on a page, the normal course
is a correction and a new release.

**Ship.** Approved by the owner on 2026-12-22 ("Ship 0.19.0"): the scope of
fifteen tasks, the merge, the tag and the publication. Pull request 160 was
merged into `main` as `5684863` with all 17 check lines passing on `ff46887`.
Continuous integration then passed on the merge commit, all nine jobs, and the
annotated tag `v0.19.0` was put on it and pushed the same day. The
[GitHub release](https://github.com/chief-builder/secure-claude-code-mcp-llm-gateway/releases/tag/v0.19.0)
is published with the 0.19.0 changelog section, its links pointed at the tag.
The branch `release-0.19.0` is deleted.

**Hygiene pass, before the ship.** The roadmap's fifteen rows read shipped, and
its current-release section is left as it is until the next release is planned.
The eight accepted decisions were listed; none was opened, since this release
changed no code or boundary they describe. `workflow/PROJECT.md` was kept
current by the tasks (the model gateway's name, the run-locally line); this pass
added and dropped nothing. `workflow/PRODUCT.md`: the Documentation capability
now reads done. The backlog gained three lines during the tasks
(`threat-model-missing-mistakes`, `scripts-say-model-gateway`,
`windows-page-host-address`) and lost one, `aws-change-models-step`, taken into
a task; none was dropped or merged here. No task folder holds a `notes.md`. The
fifteen task branches are already deleted; the release branch is deleted after
the merge. One local branch is left for the owner to delete,
`videos-at-0.19.0-with-video-files`, a backup that is never pushed.

## Next action

None. The release is shipped. The next release is planned with the
plan-release playbook; the roadmap's current-release section stays as it is
until then.
