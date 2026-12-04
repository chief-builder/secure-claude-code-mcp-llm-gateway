# Release record: 0.6.0

What was decided, what proved this release, and how to undo it.

Status: shipped 2026-12-03

**Scope.** All six planned tasks shipped and nothing slipped:
`host-rehearsal-script`, `tunnel-only-ssh-key`, `operator-permissions-boundary`,
`stream-stop-sequence-name`, `remaining-error-names` and `aws-hardening-live-run`.
The owner asked for the release to be cut on 2026-12-03 with all six merged.

**Verification.** On 2026-12-03 (the owner's date; the AWS run's record uses UTC
and says 2026-12-04), on the release commit `0535e6e`: the last task's merge plus
the version number and the changelog.

- Offline, locally: mock model 27 passed; mock tool server 28 passed; sign-in 34
  passed and 11 skipped (need Keycloak); authorization server 105 passed; gateway
  259 passed; broker 135 passed and 15 skipped (need the hardware signer); tools
  154 passed. Lint, `shellcheck` on the AWS scripts and the documentation check
  pass. Continuous integration runs the suites, lint, the documentation check and
  the host rehearsal on every pull request, the suites on Python 3.12 and 3.14.
- The host rehearsal, `bash deploy/aws/rehearse.sh`, in a local container:
  `REHEARSAL PASSED`.
- The two offline checks with the installed Claude Code 2.1.333 passed: the
  text-only profile, and the MCP check, which listed `mcp__lab__lab_echo` and
  printed the `MOCK_TOOL_OK` reply.
- Secure Enclave signer, built from the release commit to a path outside the
  repository: the broker suite ran all its tests, 150 passed and none skipped,
  the 15 hardware tests against the real Secure Enclave.
- With Keycloak running in the live lab below, the sign-in suite ran all its
  tests: 45 passed, none skipped.
- Live local lab, from a clone at the release commit, the six services started
  with the documented commands, the broker in MCP mode with `--secure-signer`. The
  owner signed in. It ended with `MCP tools: mcp__lab__lab_echo` and `MOCK_TOOL_OK
  — lab_echo returned: {"result":"MOCK_TOOL_CALL"}`. The authorization server
  logged two successful exchanges, the model gateway two successful calls, and the
  MCP gateway `tools_listed` and `tool_called`.
- **The AWS host** was not created again for the release. It was proven live in
  the last task, at commit `f2504dd`: two hosts, the tunnel key's refusals, the
  broker's run, the lab user's permissions and their refusals, and the
  stop-sequence check against Bedrock
  ([record](aws-hardening-live-run/outcome.md)). Since `f2504dd` the template,
  the host scripts and every component are unchanged, byte for byte. What
  changed afterwards is one line of `deploy/aws/operator-policy.json`, which was
  run on AWS in that same session as the owner pasted it, and wording.
- Not verified for this release: the failure names changed by
  `remaining-error-names`, against running services on the release commit (they
  were shown live in the task and are covered offline); the AWS host with the
  hardware signer; the 3-hour power-off and a failed creation kept for reading;
  and the items each task's record lists as not checked. The three checks
  deferred from 0.2.0 remain deferred.

**Upgrade path.** From 0.5.0, exercised on 2026-12-03 in a throwaway clone under
the home folder.

- Checked out `v0.5.0`, installed with `uv sync --locked`, and ran its suites: 27;
  28; 34 and 11 skipped; 98; 221; 127 and 15 skipped; tools 65.
- Still on `v0.5.0`, created a lab with its quickstart setup block and its MCP
  setup block.
- Switched in place to the release commit and ran `uv sync --locked`. It changed
  the project's own version and nothing else: no dependency was added, removed
  or changed. Then all six suites and the tools tests, with the counts above.
- The live run above used that lab: keys, certificates, policies and nonce keys
  written under 0.5.0, services run under 0.6.0. So a lab created under 0.5.0
  keeps working.
- The quickstart, the MCP gateway's README and the Secure Enclave signer's
  source are identical in the two versions.

Nothing that worked in the local lab under 0.5.0 stops working. What changes on
purpose, all in the changelog:

- **The AWS procedure is not compatible with 0.5.0's.** The template's SSH key
  parameter is replaced by two, the certificates are fetched differently, and
  the lab's AWS user needs a second policy and a replaced first one. A stack
  made with 0.5.0 is deleted before updating. Intended by `tunnel-only-ssh-key`
  and `operator-permissions-boundary`. Not exercised: deleting a 0.5.0 stack
  with the new policy; none existed.
- A streamed Bedrock reply names its one stop sequence where it gave `null`.
  Intended by `stream-stop-sequence-name`.
- Some failures are logged under different names, unplanned errors now write an
  audit line everywhere, and a gateway keeps using signing keys it has already
  checked through every kind of connection error. Intended by
  `remaining-error-names`, whose plan the owner approved.

**Rollback plan.** Nothing is deployed, so a rollback is removing the tag and the
GitHub release. A user who hits a problem can return to `v0.5.0` with
`git checkout v0.5.0` and `uv sync --locked`; a lab folder needs no change. Anyone
with an AWS host made with 0.6.0 deletes its stack first, with the command in
`deploy/aws/README.md`. The lab's AWS user keeps working for 0.5.0 with the 0.6.0
policy only in part: 0.5.0's template makes a role without the ceiling, which the
new policy refuses, so going back on AWS also means putting 0.5.0's policy back.
The signal would be a documented command that fails after the update, a model or
tool call that worked under 0.5.0 and fails under 0.6.0 for a reason the
changelog does not give, an AWS resource the delete step leaves behind, or a
secret found in the tagged history. For a defect, the normal course is a fix and
a new release.

**Ship.** The owner approved the ship on 2026-12-03. Commit `01c68e6` on `main`,
the merge of the release pull request, was tagged `v0.6.0` after continuous
integration passed on it, and the GitHub release was published with the 0.6.0
changelog section. Its content is the verified commit `0535e6e` plus this record.
Nothing is deployed.

**Hygiene pass, after the ship.** The roadmap's six rows all read shipped. The
accepted decisions were listed; 0001 and 0002, the two this release's changes
touch, still match what was built: one host reached by tunnels, and the signing
key a file. The spec of `aws-single-host` in 0.5.0 describes one SSH key for
everything, which this release replaced, and is marked superseded in part. The
capability map gained two done lines, the tunnel-only key and the rehearsal. One
diagram said an unplanned error is logged on the model path only, which this
release changed, and was corrected. No task folder has leftover notes, and no
task branch remains. Nothing was dropped from the backlog or the debt register;
this release added three backlog lines from its live run.

Left with the owner:

- The lab's AWS user, `secure-claude-lab-operator`, still exists with its access
  key inactive, and so do its two policies. Deleting them is in
  `deploy/aws/README.md`.
- The bills, to read and add to the live run's record. On the backlog.

## Next action

None. The release is shipped. Next is planning the release after 0.6.0.
