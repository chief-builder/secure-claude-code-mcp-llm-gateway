# Release record: 0.9.0

What was decided, what proved this release, and how to undo it.

Status: shipped 2026-12-08

**Scope.** Four tasks shipped, all that were planned: `bedrock-tool-use`,
`real-model-tool-call` with its live run on AWS, and the two fixes
`mcp-reply-write-failure` and `broker-deep-body-rewrite`. One unplanned change
came out of the live run and is part of `real-model-tool-call`: the adapter
accepts the `type` mark Bedrock puts on a tool call (pull request 70). Nothing
slipped. The owner asked for the release to be cut on 2026-12-07 with all four
merged, which is taken as approval of that scope.

**Verification.** On 2026-12-07 and 2026-12-08, on the release commit
`3b7632a`: the last task's merge plus the version number and the changelog.

- Offline, locally (Python 3.14.7): mock model 27 passed; mock tool server 28
  passed; sign-in 34 passed and 13 skipped (need Keycloak); authorization
  server 251 passed; gateway 576 passed; broker 161 passed and 15 skipped (need
  the hardware signer); tools 185 passed. Lint, `shellcheck` on the AWS scripts
  and the documentation check pass. No test is marked as expected to fail.
- The property tests' deliberate changes to the code: 210 mutants, 210 caught.
  The model checking list: 12 mutants, 12 caught.
- Every model, in the pinned Docker image: 51 checks, 51 as expected.
- The host rehearsal, `bash deploy/aws/rehearse.sh`, in a local container:
  `REHEARSAL PASSED` both times.
- The three offline checks with the installed Claude Code 2.1.337 passed: the
  text-only profile; the MCP check, which printed the `MOCK_TOOL_OK` reply; and
  the MCP check with the Bedrock adapter and a stand-in for Bedrock, which
  printed `BEDROCK_TOOL_OK`. The same Claude Code version as at the last
  release.
- Secure Enclave signer, built from the release commit to a path outside the
  repository: the broker suite ran all its tests, 176 passed and none skipped,
  the 15 hardware tests against the real Secure Enclave.
- With Keycloak running in the live lab below, the sign-in suite ran all its
  tests: 47 passed, none skipped.
- On Linux with Python 3.12: each task's suites were run in a `python:3.12-slim`
  container in its own task, and continuous integration runs every suite on
  3.12 and 3.14. Not run again in a container for the release commit, which
  adds the version number and the changelog only.
- **The live run on AWS with a real model** is the release's headline and was
  done in its task on 2026-12-07
  ([record](real-model-tool-call/outcome.md)): Claude Haiku 4.5 on Bedrock
  chose and called `lab_echo` for both users, the probe passed in both reply
  forms, and the host's logs name each call. It ran the gateway at commit
  `dc36973`. The two fixes merged after it change the MCP gateway and the
  broker only for bodies nested tens of thousands of levels deep, and were not
  run on AWS.
- Not verified for this release: the AWS host at the release commit, which was
  not created again (the template and the host's set-up script are unchanged
  since 0.7.0, and the rehearsal passed); any model other than Claude Haiku
  4.5; a tool call cut off by the output limit, a block for thinking, and two
  calls in one live reply; the two fixes under a real web server by anyone but
  the second task's verifier; and the items each task's record lists as not
  checked. The two checks deferred from 0.2.0, and the local-lab half of the
  third, remain deferred.

**Upgrade path.** From 0.8.0, exercised on 2026-12-08 in a throwaway clone
under the home folder.

- Checked out `v0.8.0`, installed with `uv sync --locked`, and ran its suites:
  27; 28; 34 and 13 skipped; 251; 362; 156 and 15 skipped; tools 185.
- Still on `v0.8.0`, created a lab with its quickstart set-up block and its MCP
  set-up block, pasted into an interactive shell.
- Switched in place to the release commit and ran `uv sync --locked`. It
  changed the project's own version and nothing else. Then all six suites and
  the tools tests: 27; 28; 34 and 13 skipped; 251; gateway 575 passed and 1
  skipped; broker 161 and 15 skipped; tools 185. The clone runs the Python
  3.14.7 that `uv` installs, which differs from this project's own environment
  in how deep its JSON reader goes; the one skipped test is a depth test that
  says so.
- **A lab created under 0.8.0 keeps working.** With that lab's keys,
  certificates and policies and the services run under 0.9.0, Keycloak started
  from 0.9.0's realm file, and the broker in MCP mode with `--secure-signer`,
  signed in as `synthetic-employee`: it ended with `MCP tools:
  mcp__lab__lab_echo` and `MOCK_TOOL_OK`, exit code 0, at the first attempt.
  The authorization server logged two successful exchanges; the model gateway
  two `invocation_succeeded`; the MCP gateway `discovered`, `tools_listed` and
  `tool_called` under `synthetic-gateway-subject-01`. No traceback in any log.
- The quickstart, the MCP gateway's README, the Keycloak files, the AWS
  template, the host's set-up script, the mock model, the mock tool server, the
  authorization server and the Secure Enclave signer's source are identical in
  the two versions. No dependency changed.

Nothing that worked in the lab under 0.8.0 stops working. What changes on
purpose, all in the changelog:

- The broker's prompt in MCP mode is a new sentence. The mock model answers as
  before. Intended by `real-model-tool-call`.
- The broker accepts `--mcp-gateway-ca` with `--text-only`, which it refused.
  Intended by `real-model-tool-call`, with the owner's approval of the plan.
- A Bedrock route may list `tool_use`; a route without it behaves as before.
  Intended by `bedrock-tool-use`.
- Three inputs nested very deeply get a planned refusal where they got a 500,
  or a refusal that blamed the wrong side. Intended by
  `mcp-reply-write-failure` and `broker-deep-body-rewrite`.

**Rollback plan.** Nothing is deployed, so a rollback is removing the tag and
the GitHub release. A user who hits a problem can return to `v0.8.0` with
`git checkout v0.8.0` and `uv sync --locked`. A lab folder made under 0.9.0
works there too: no file a lab holds changed format; this direction was not
exercised. A routes file that lists `tool_use` is refused by 0.8.0, so on the
AWS host a rollback of the gateway also means running `use-bedrock.sh` again.
The signal would be a documented command that fails after the update, a model
or tool call that worked under 0.8.0 and fails under 0.9.0 for a reason the
changelog does not give, a tool call passed on that the model did not make or
to a tool that was not offered, or a secret found in the tagged history. For a
defect, the normal course is a fix and a new release.

**Ship.** The owner approved the ship on 2026-12-08. Commit `e6fb57f` on
`main`, the merge of the release pull request, was tagged `v0.9.0` after
continuous integration passed on it (all six jobs), and the GitHub release was
published with the 0.9.0 changelog section. Its content is the verified commit
`3b7632a` plus this record. Nothing is deployed.

**Hygiene pass, after the ship.** The roadmap's four rows all read shipped. The
four accepted decisions were listed; the one this release came near, MCP
through the broker with its own tokens, still describes the code: the broker's
relay and its tokens did not change, only which options may be combined. The
capability map already carried this release's lines, both done. The pitfalls in
`workflow/PROJECT.md` were read; this release added four and none is out of
date. Three of them are now about how deep JSON may be nested and where it is
written; if a fourth arrives they belong together in a project skill. No task
left working notes behind, and no task branch remains. Nothing was dropped
from the backlog or the debt register; this release added one backlog line,
for a reason in the gateway's `bedrock_rejected` log line.

Left with the owner: the lab's AWS user `secure-claude-lab-operator` still
exists with its access key inactive, and the stack of the live run is deleted.

## Next action

None. The release is shipped. Next is planning the release after 0.9.0; the
roadmap's tentative list starts with addresses as configuration, then Windows
support.
