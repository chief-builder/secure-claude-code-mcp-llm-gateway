# Release record: 0.17.0

What was decided, what proved this release, and how to undo it.

Status: shipped 2026-12-15

**Scope.** The four tasks the release was planned with on 2026-12-14 are all
shipped, and nothing slipped. The owner asked for the release on 2026-12-15, with
this state in front of them.

| Task | How it ended | Pull request |
|---|---|---|
| `claude-code-release-check` | shipped | 130, 131 |
| `broker-failure-map` | shipped | 132 |
| `broker-timing` | measured, no code change | 133 |
| `broker-failure-reasons` | shipped | 134 |

**Verification.** On 2026-12-15, on `main` at `105dfbb` (the merge of pull request
134). The release branch adds this record, the changelog and the version number,
and changes no code.

Since 0.16.0 the code outside tests changed in three files: the new
`components/broker/broker_reasons.py`, `components/broker/broker.py` and
`components/oauth-lab/login.py`. One CI workflow was added. No dependency changed.

- Live, in a fresh clone at `105dfbb`, with the quickstart's own blocks and the
  owner signing in at Keycloak: the broker ran Claude Code 2.1.337 to `MOCK_OK`,
  exit 0, once with the software key and once with the Secure Enclave key.
- The headline change on the same lab, with the servers stopped one after another:
  the broker said that the model gateway, then the authorization server, then
  Keycloak gave no answer, exit 1 each time. Before the merge the real broker was
  also run with a refused key, a missing authority file, no Claude Code and a
  helper that is none; each got its own line.
- The sign-in suite with Keycloak running: 183 passed, none skipped. The hardware
  tests with the Secure Enclave helper built from this version: 41 passed, 8
  skipped (Windows only).
- Offline on the owner's Mac (Python 3.14.7), during the last task: mock model 27
  passed; mock tool server 33; sign-in 160 (23 skipped); authorization server 275
  (16 skipped); gateway 670; broker 419 (66 skipped); tools 185. The broker's was
  run on the final code; the others before a last change to `broker_reasons.py`,
  which none of them uses.
- Linux with Python 3.12 in a container: sign-in 160 and broker 415 passed. The
  final code of the broker and the sign-in.
- The whole main list of deliberate mistakes on the final code: 364 of 364 caught.
  The two Windows lists in CI: 19 of 19 and 15 of 15.
- The three offline checks with the real Claude Code 2.1.337 passed.
- Continuous integration on `105dfbb`: all eight jobs, the Windows jobs and the
  host rehearsal among them, and the job with the newest Claude Code.
- Each of the four tasks had an independent verifier pass, answered in its
  outcome page. The release branch had none: it changes no code.
- Not verified for this release: anything on AWS; a Windows laptop with a TPM; a
  live interactive session, though the code that starts one changed (its offline
  tests pass); MCP mode in the live lab; the TLA+ models, which were not
  rerun (of the files they describe only `broker.py` changed, by marks that say
  which stage it is in). The two checks deferred from
  0.2.0.

**Upgrade path.** From 0.16.0, exercised. The lab folder of the live runs above was
made with `v0.16.0`'s own block; then the clone was moved to `105dfbb` and
`uv sync --locked` run, which changed nothing. Keys, certificates, policy and
Keycloak's realm worked as they were. The helper's source is the same in both
versions, so one built under 0.16.0 needs no rebuild.

What someone might notice: one more line on standard error when the broker stops;
no traceback for an error it does not expect; and a more exact message from the
stand-alone sign-in, for anyone who searches for the old words.

**Rollback plan.** Nothing is deployed, so a rollback is removing the tag and the
GitHub release. A user who hits a problem returns to `v0.16.0` with
`git checkout v0.16.0` and `uv sync --locked`; the lab folder needs nothing. This
direction was not exercised. The signal would be a broker that stops where 0.16.0
did not, a reason that names the wrong cause, or a secret or local detail found in
the tagged history. For a defect, the normal course is a fix and a new release.

**Ship.** The owner approved the ship on 2026-12-15, with the list of what was not
verified in front of them. The release pull request (135) was merged after its
seventeen checks passed; its head was `32c9aaf`. The merge commit `11a8934` on
`main`, whose files are exactly that head's, was tagged `v0.17.0` after continuous
integration passed on it (all eight jobs, and the job with the newest Claude
Code), and the GitHub release was published with the 0.17.0 changelog section, its
links pointed at the tag and each opened. Nothing is deployed.

**Hygiene pass, after the ship.** The roadmap's four rows read shipped. The seven
accepted decisions were listed; the three that touch the broker (0003, 0005, 0006)
were searched for the words this release changed, and none speaks of them.
`workflow/PROJECT.md` gained one pitfall in the release (an error raised while
another is cleared up), had one replaced (the broker now says why it stopped) and
two test counts corrected; this pass added that CI runs only the two Windows lists
of deliberate mistakes. None was dropped. The capability map gained one line. The
backlog lost `broker-unnamed-errors`, which is fixed; this pass dropped none. One
working-notes file was deleted, its content being in the outcome page and the
pitfalls, and three status lines were made true. The branches of the four tasks
and of the release are deleted.

Not done by this pass: the roadmap still shows 0.17.0 as the current release.
The tasks for 0.18.0 are already named there; confirming them is release planning.

## Next action

None. The release is shipped. Next is planning 0.18.0.
