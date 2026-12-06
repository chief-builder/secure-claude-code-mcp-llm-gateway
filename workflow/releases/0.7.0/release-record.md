# Release record: 0.7.0

What was decided, what proved this release, and how to undo it.

Status: shipped 2026-12-06

**Scope.** All four planned tasks shipped and nothing slipped:
`second-synthetic-user`, `second-mac-on-the-host`, `host-unused-services` and
`two-mac-live-run`. The owner asked for the release to be cut on 2026-12-06 with
all four merged, which is taken as approval of that scope.

**Verification.** On 2026-12-06, on the release commit `7f8685d`: the last task's
merge plus the version number and the changelog.

- Offline, locally: mock model 27 passed; mock tool server 28 passed; sign-in 34
  passed and 13 skipped (need Keycloak); authorization server 111 passed; gateway
  260 passed; broker 135 passed and 15 skipped (need the hardware signer); tools
  185 passed. Lint, `shellcheck` on the AWS scripts and the documentation check
  pass.
- The host rehearsal, `bash deploy/aws/rehearse.sh`, in a local container:
  `REHEARSAL PASSED` both times, 313 checks as one Mac and 354 as two.
- The two offline checks with the installed Claude Code 2.1.337 passed: the
  text-only profile, and the MCP check, which listed `mcp__lab__lab_echo` and
  printed the `MOCK_TOOL_OK` reply. Claude Code was 2.1.333 at the last release.
- Secure Enclave signer, built from the release commit to a path outside the
  repository: the broker suite ran all its tests, 150 passed and none skipped,
  the 15 hardware tests against the real Secure Enclave.
- With Keycloak running in the live lab below, the sign-in suite ran all its
  tests: 47 passed, none skipped, each of the two users signing in among them.
- **Live local lab, the second user.** From a clone at the release commit, a lab
  made with 0.7.0's two set-up blocks pasted into an interactive shell, the
  services started with the documented commands, the broker in MCP mode with
  `--secure-signer`, signed in as `synthetic-analyst`. It ended with `MCP tools:
  mcp__lab__lab_add, mcp__lab__lab_echo` and `MOCK_TOOL_OK`. The MCP gateway
  logged `discovered`, `tools_listed` and `tool_called tool=lab_echo` under
  `synthetic-gateway-subject-02`; the authorization server two successful
  exchanges and the model gateway two successful calls. One departure from the
  documented steps: Keycloak was left running from the run under "Upgrade path"
  with that lab's certificate, so that the owner did not have to sign in a
  third time; the new lab's own Keycloak certificate was not used.
- The first user's live run is the one under "Upgrade path".
- **The AWS host** was not created again for the release. It was proven live in
  the last task on 2026-12-06, at commit `76bd458`, with two Macs
  ([record](two-mac-live-run/outcome.md)). Since `76bd458` the template, the
  host's set-up script and every component are unchanged, byte for byte. What
  changed afterwards: one line of `deploy/aws/rehearse-checks.sh`, which runs
  only in the rehearsal, and wording.
- Not verified for this release: two users in one live local session at the
  same moment (not possible on one Mac; done on AWS with two); a call to
  `lab_add` against running services (covered offline); Bedrock, which did not
  change; the AWS host with the hardware signer; a failed creation kept for
  reading and the 3-hour power-off; and the items each task's record lists as
  not checked. The two checks deferred from 0.2.0, and the local-lab half of
  the third, remain deferred.

**Upgrade path.** From 0.6.0, exercised on 2026-12-06 in a throwaway clone under
the home folder.

- Checked out `v0.6.0`, installed with `uv sync --locked`, and ran its suites: 27;
  28; 34 and 11 skipped; 105; 259; 135 and 15 skipped; tools 154.
- Still on `v0.6.0`, created a lab with its quickstart set-up block and its MCP
  set-up block, pasted into an interactive shell.
- Switched in place to the release commit and ran `uv sync --locked`. It changed
  the project's own version and nothing else: no dependency was added, removed
  or changed. Then all six suites and the tools tests, with the counts above.
- **A lab created under 0.6.0 keeps working for the first user.** With that
  lab's keys, certificates and policies and the services run under 0.7.0, the
  broker in MCP mode with `--secure-signer`, signed in as `synthetic-employee`,
  ended with `MCP tools: mcp__lab__lab_echo` and `MOCK_TOOL_OK`. The MCP gateway
  logged the three events under `synthetic-gateway-subject-01`.
- **That lab refuses the second user, as the changelog says.** Signed in as
  `synthetic-analyst` against the same lab, the broker ended with
  `session_failed` and the authorization server logged `subject_rejected`. No
  token was issued.
- The Secure Enclave signer's source is identical in the two versions. The two
  set-up blocks differ, by the second user; every other documented block of the
  quickstart and the MCP gateway's README is identical.

Nothing that worked in the local lab under 0.6.0 stops working. What changes on
purpose, all in the changelog:

- **On AWS, the lab user's policy needs replacing,** for one added listing
  permission that a "nothing left" check uses. Intended by
  `host-unused-services`. With the old policy the stack is expected to work and
  that one check to be refused; not tried. Not exercised: a stack made with 0.6.0 updated in place; the
  procedure is to delete the stack after every session, and none existed.
- The host no longer has EC2 Instance Connect or the Systems Manager agent.
  Intended by `host-unused-services`; the lab never used either.
- The command for a changed address names every parameter. Intended by
  `second-mac-on-the-host`; 0.6.0's command still runs, with the fault the
  changelog describes.

**Rollback plan.** Nothing is deployed, so a rollback is removing the tag and the
GitHub release. A user who hits a problem can return to `v0.6.0` with
`git checkout v0.6.0` and `uv sync --locked`. A lab folder made under 0.7.0 works
there too: 0.6.0's services read the same policy files, and the second user in
them is simply one more entry; this direction was not exercised. Anyone with an
AWS host made with 0.7.0 deletes its stack first, with the command in
`deploy/aws/README.md`; the lab's AWS user keeps working for 0.6.0 with the 0.7.0
policy, which only adds a permission. The signal would be a documented command
that fails after the update, a model or tool call that worked under 0.6.0 and
fails under 0.7.0 for a reason the changelog does not give, a user served under
the other user's identity or tools, an AWS resource the delete step leaves
behind, or a secret found in the tagged history. For a defect, the normal
course is a fix and a new release.

**Ship.** The owner approved the ship on 2026-12-06. Commit `031ea25` on `main`,
the merge of the release pull request, was tagged `v0.7.0` after continuous
integration passed on it, and the GitHub release was published with the 0.7.0
changelog section. Its content is the verified commit `7f8685d` plus this record.
Nothing is deployed.

**Hygiene pass, after the ship.** The roadmap's four rows all read shipped. The
accepted decisions were listed; 0001, the one this release's changes touch, still
holds: one host reached by tunnels. Its consequences list four things two people
on two Macs would need "that the lab does not have yet"; this release built all
four. A decision record is not edited silently, so that sentence is left as it
is and put to the owner. The spec of `aws-single-host` in 0.5.0 describes SSH
from one address, to which this release added an optional second, and its
status note says so now. The capability map already carried this release's
three done lines. The pitfalls in `workflow/PROJECT.md` were read and none is
out of date. The notes taken during `two-mac-live-run` are deleted; what they
held is in that task's outcome, and the file is in the history at `031ea25`. No
task branch remains. Nothing was dropped from the backlog or the debt register;
this release added three backlog lines from its live run.

Left with the owner:

- Whether to add a dated line to decision 0001 saying that its four missing
  things were built in 0.7.0.
- The lab's AWS user, `secure-claude-lab-operator`, still exists with its access
  key inactive, and so do its two policies. Deleting them is in
  `deploy/aws/README.md`.
- The bills, to read and add to the live runs' records. On the backlog.

## Next action

None. The release is shipped. Next is planning the release after 0.7.0.
