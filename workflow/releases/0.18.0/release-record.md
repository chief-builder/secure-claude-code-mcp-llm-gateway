# Release record: 0.18.0

What was decided, what proved this release, and how to undo it.

Status: verifying

**Scope.** Approved by the owner on 2026-12-19. The four tasks the release was
planned with on 2026-12-16 are all shipped, and nothing slipped. One change that
was not planned rides along: pull request 141, which brought the pages in line
with the code, wording only.

| Task | How it ended | Pull request |
|---|---|---|
| `broker-helper-death-exit-code` | shipped | 138 |
| `shape-outside-tool-server` | decided, no code change | 139 |
| `outside-tool-server` | shipped | 140 |
| `real-model-long-session` | run live, no code change | 142 |

**Verification.** On 2026-12-19, on `main` at `c41d832` (the merge of pull request
142). The release branch adds this record, the changelog and the version number,
and changes no code.

- Offline on the owner's Mac: mock model 36 passed; mock tool server 33; sign-in
  161 (23 skipped, live Keycloak); authorization server 275 (16 skipped,
  Windows only); gateway 837; broker 429 (66 skipped: 49 hardware, 17 Windows
  only); tools 185. Lint and the docs check pass.
- Continuous integration on `c41d832`: all nine lines passed, the two Windows
  jobs, the host rehearsal and the job with the newest Claude Code among them.

The rest is filled in as it is run.

**Upgrade path.** Not yet exercised.

**Rollback plan.** Not yet written.

**Ship.** Not yet approved.

## Next action

The whole main list of deliberate mistakes is running. Then the live lab run with
the owner, which starts from a clone at `v0.17.0` and so is also the upgrade check;
then the changelog and the version number.
