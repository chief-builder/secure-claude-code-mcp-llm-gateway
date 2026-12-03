# Release record: 0.5.0

What was decided, what proved this release, and how to undo it.

Status: shipped 2026-12-02

**Scope.** All five planned tasks shipped and nothing slipped:
`signer-failure-reporting`, `tool-failure-exit-code`, `tool-server-error-event`,
`aws-single-host` and `bedrock-stop-sequence-live`. The owner asked for the release
to be cut on 2026-12-02 with all five merged. Three documentation changes made
between 0.4.0 and the first task are also in it: the explainer video, the README's
component map and the stronger-verification backlog line.

**Verification.** On 2026-12-02, on the release commit `d819a5f` (the last task's
merge plus the version number and the changelog).

- Offline, locally: mock model 27 passed; mock tool server 28 passed; sign-in 34
  passed and 11 skipped (need Keycloak); authorization server 98 passed; gateway
  221 passed; broker 127 passed and 15 skipped (need the hardware signer); tools
  65 passed. Lint, `shellcheck` on the three AWS scripts and the documentation
  check pass. Continuous integration runs the Python suites, lint and the
  documentation check on Python 3.12 and 3.14.
- The two offline checks with the installed Claude Code 2.1.333 passed: the
  text-only profile, and the MCP check, which listed `mcp__lab__lab_echo` and
  printed the `MOCK_TOOL_OK` reply.
- Secure Enclave signer, built from the release commit to a path outside the
  repository: the broker suite ran all its tests, 142 passed and none skipped,
  the 15 hardware tests against the real Secure Enclave.
- Live local lab, three runs of the broker in MCP mode with `--secure-signer`,
  from a clone at the release commit, the six services started with the
  documented commands. The owner signed in once; the later runs reused the
  browser's session.
  1. *The ordinary run.* `MCP tools: mcp__lab__lab_echo`, `MOCK_TOOL_OK — lab_echo
     returned: {"result":"MOCK_TOOL_CALL"}`, exit code 0.
  2. *The tool server killed after the tool list.* The MCP gateway logged
     `upstream_failed` with the user and the tool. The broker printed `A tool call
     failed or was refused` and the model's `MOCK_TOOL_FAILED` reply, and exited
     with code 1. This shows `tool-failure-exit-code` and the broker side of
     `tool-server-error-event` on the release commit.
  3. *The signer helper killed after the first relayed request.* The broker logged
     `session_cancelled` and exited with code 130. No request fell in the moment
     between the helper's death and the shutdown, so `signer_unavailable` was not
     seen in this run; it was seen live in the task, and the hardware tests above
     cover it. No failed request was logged as a success.

  Across the three runs the authorization server logged six successful exchanges
  and the model gateway four successful calls.
- The AWS host was not created again for the release. It was proven live twice
  during the tasks, at commits `30edc1d` and `6372f91`. Since the second of those,
  the template and the host's set-up script are unchanged, byte for byte. What
  changed afterwards is six lines of input checking in `use-bedrock.sh`, rehearsed
  in a container, and wording in the README. See the two tasks' records.
- Not verified for this release: the Bedrock backend on the release commit (it
  ran live at `6372f91`, where the adapter is the same); the changed
  `use-bedrock.sh` on a live host; the AWS host with the hardware signer; a tool
  call refused by policy against running services (covered offline); and the
  items each task's record lists as not checked. The three checks deferred from
  0.2.0 remain deferred.

**Upgrade path.** From 0.4.0, exercised on 2026-12-02 in a throwaway clone under
the home folder.

- Checked out `v0.4.0`, installed with `uv sync --locked`, and ran its suites: 27;
  28; 34 and 11 skipped; 98; 176; 82 and 13 skipped; tools 28.
- Still on `v0.4.0`, created a lab with its quickstart setup block and its MCP
  setup block.
- Switched in place to the release commit and ran `uv sync --locked`. It installed
  one package, `pyyaml`, used only by a test, and changed the project's own
  version; no other dependency changed. Then all six suites, the tools tests, lint
  and the documentation check, with the counts above.
- The live runs above used that lab: keys, certificates, policies and nonce keys
  written under 0.4.0, services run under 0.5.0. So a lab created under 0.4.0
  keeps working.
- The quickstart's shell blocks and the MCP README's setup, service and broker
  blocks are identical in the two versions.
- The Secure Enclave signer's source is unchanged since 0.4.0, so a signer built
  then keeps working. Not exercised: an old binary was not kept to run.

No command that worked under 0.4.0 stops working. Three behaviors change on
purpose, all in the changelog:

- The broker exits with code 1, where it exited with 0, when a tool call it
  relayed failed or was refused. Intended by `tool-failure-exit-code`.
- With the hardware signer stopped, the broker answers 503 where it answered a
  bare 500. Intended by `signer-failure-reporting`.
- Some log lines are named differently: `upstream_failed` for a broken tool-server
  connection, `invocation_failed` for an unplanned error on the model path.
  Intended by `tool-server-error-event` and `signer-failure-reporting`.

**Rollback plan.** Nothing is deployed, so a rollback is removing the tag and the
GitHub release. A user who hits a problem can return to `v0.4.0` with
`git checkout v0.4.0` and `uv sync --locked`; a lab folder needs no change. Anyone
who created an AWS host with `deploy/aws` deletes its stack first, with the command
in that folder's README, because 0.4.0 has no such folder to delete it with. The
signal would be a documented command that fails after the update, a model or tool
call that worked under 0.4.0 and fails under 0.5.0 for a reason the changelog does
not give, an AWS resource the delete step leaves behind, or a secret found in the
tagged history. For a defect, the normal course is a fix and a new release.

**Ship.** The owner approved the ship on 2026-12-02. Commit `82b30b6` on `main`,
the merge of the release pull request, was tagged `v0.5.0` after continuous
integration passed on it, and the GitHub release was published with the 0.5.0
changelog section. Its content is the verified commit `d819a5f` plus this record.
Nothing is deployed.

**Hygiene pass, after the ship.** The roadmap's five rows all read shipped. The
accepted decisions were listed; 0001 and 0002, the two this release's changes
touch, still match what was built: one host, services apart by operating-system
user, the AWS role kept from the identity processes, and the signing key a file,
with the README saying so. No spec of an earlier release describes behavior this
release changed, so none is marked superseded. The root README's documentation
list gained the two explanation pages added in this release. The capability map
gained one planned line, naming the matched stop sequence in a streamed Bedrock
reply. No task folder has leftover notes, and no task branch remains. Nothing was
dropped from the backlog or the debt register; this release added nine backlog
lines, all from its verifiers' findings and its live runs.

One thing is left with the owner: the AWS user made for the lab,
`secure-claude-lab-operator`, still exists with its access key deactivated, and
its policy with it. Deleting them is in `deploy/aws/README.md`.

## Next action

None. The release is shipped. Next is planning the release after 0.5.0.
