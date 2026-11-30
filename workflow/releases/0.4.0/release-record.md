# Release record: 0.4.0

What was decided, what proved this release, and how to undo it.

Status: shipped 2026-11-29

**Scope.** All four planned tasks shipped and nothing slipped:
`tool-list-paging`, `scripted-mock-model`, `signer-mcp-address` and
`bearer-mode-decision`. The owner asked for the release to be cut on 2026-11-29
with all four merged.

**Verification.** All on 2026-11-29, on the release commit `431121f` (the last
task's merge plus the version number and the changelog).

- Offline, locally: mock model 27 passed; mock tool server 28 passed; sign-in 34
  passed and 11 skipped (need Keycloak); authorization server 98 passed; gateway
  176 passed; broker 82 passed and 13 skipped (need the hardware signer); tools 28
  passed. Lint and the documentation check pass. Continuous integration runs the
  same on Python 3.12 and 3.14.
- The two offline checks with the installed Claude Code 2.1.332 passed: the
  text-only profile, and the MCP check, which listed `mcp__lab__lab_echo` and
  printed the `MOCK_TOOL_OK` reply with the tool's result.
- Secure Enclave signer, built from the release commit to a path outside the
  repository: the broker suite ran all its tests, 95 passed and none skipped, the
  13 hardware tests against the real Secure Enclave.
- Live lab, the release's headline: six services started with the documented
  commands, then the broker in MCP mode with `--secure-signer`, the owner signing
  in on the first attempt. The broker logged `hardware_signer_selected`,
  `login_succeeded` and `exchange_verified`, printed
  `MCP tools: mcp__lab__lab_echo` and
  `MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}`, and exited
  with code 0. The MCP gateway logged one nonce challenge, `discovered`,
  `tools_listed` and one `tool_called`. The model gateway logged one nonce
  challenge and two successful calls; the authorization server one nonce
  challenge and two successful exchanges. This run also covers the model path
  through the broker and the token exchange for both kinds of token.
- Bearer mode, live, earlier the same day during `bearer-mode-decision`, one
  commit before that task's final fix: with `--allow-bearer` on both services
  the two Bearer probes passed, and the DPoP probe passed with the quickstart's
  commands. On the final code the refusals and both start-ups were repeated.
  See that task's `outcome.md`.
- Not verified for this release: the Bedrock backend; the broker with the
  software key against running services (covered by the offline Claude Code
  checks and by the DPoP probe); a paged tool list against a running tool
  server, since the mock tool server sends one page (covered offline); a refused
  or failed tool call against running services. The three checks deferred from
  0.2.0 remain deferred.

**Upgrade path.** From 0.3.0, exercised on 2026-11-29 in a throwaway clone under
the home folder.

- Checked out `v0.3.0`, installed with `uv sync --locked`, and ran its suites: 8;
  28; 34 and 11 skipped; 88; 160; 82 and 6 skipped; tools 28.
- Still on `v0.3.0`, created a lab with its quickstart setup block and its MCP
  setup block.
- Switched in place to the release commit, ran `uv sync --locked` (it changes
  only the project's own version; no dependency changed), and ran all six suites,
  the tools tests, lint and the documentation check, with the counts above.
- The live run above used that lab: keys, certificates, policies and nonce keys
  written under 0.3.0, services run under 0.4.0. So a lab created under 0.3.0
  keeps working.
- The quickstart's shell blocks and the MCP setup block are identical in the two
  versions.

Two compatibility breaks, both intended and both in the changelog:

- A command that starts the authorization server with an exchange policy, or the
  model gateway, without DPoP options now fails until `--allow-bearer` is added.
  Shown in the clone: the 0.3.0 Bearer command for the authorization server
  exited with code 2 and the message naming both choices. Intended by the
  `bearer-mode-decision` spec. Shortened option names are also no longer
  accepted by those two commands.
- A Secure Enclave signer built from 0.3.0 does not sign for the MCP gateway's
  address. It still works without MCP mode; for MCP mode it is built again.
  Intended by the `signer-mcp-address` spec. Not exercised: an old signer binary
  was not run against the new broker.

**Rollback plan.** Nothing is deployed, so a rollback is removing the tag and the
GitHub release. A user who hits a problem can return to `v0.3.0` with
`git checkout v0.3.0` and `uv sync --locked`; a lab folder needs no change, and
anyone who added `--allow-bearer` to a command removes it again. The signal would
be a documented command that fails after the update, a model or tool call that
worked under 0.3.0 and fails under 0.4.0 for a reason the changelog does not
give, or a secret found in the tagged history. For a defect, the normal course is
a fix and a new release.

**Ship.** The owner approved the ship on 2026-11-29. Commit `38dc871` on `main`,
the merge of the release pull request, was tagged `v0.4.0` after continuous
integration passed on it, and the GitHub release was published with the 0.4.0
changelog section. Its content is the verified commit `431121f` plus this record.
Nothing is deployed.

**Hygiene pass, after the ship.** The roadmap's four rows all read shipped. The
accepted decisions were listed; 0003, the one this release's changes touch, still
matches the code, and it says nothing about paging, the tool call or the signer
that 0.4.0 changed. Two 0.3.0 specs that 0.4.0 changed the behavior of,
`mcp-gateway` and `broker-mcp-endpoint`, are marked superseded in part with a
pointer to the newer spec. Two stale statements in the root README's Known
limitations were corrected: that the broker runs Claude Code with all tools
disabled, and that tool use is rejected everywhere. The Sender-constrained access
capability, now fully done, was collapsed to one line in the product file. No
task folder has leftover notes, and no task branch remains. Nothing was dropped
from the backlog or the debt register.

## Next action

None. The release is shipped. Next is planning the release after 0.4.0.
