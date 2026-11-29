# Release record: 0.3.0

What was decided, what proved this release, and how to undo it.

Status: shipped 2026-11-28

**Scope.** All five planned tasks shipped and nothing slipped:
`rfc-10070-assertion-type`, `mcp-tokens`, `mock-mcp-server`, `mcp-gateway` and
`broker-mcp-endpoint`. The owner asked for the release to be cut on 2026-11-28 with
all five merged.

**Verification.**

- Offline, on the release commit, locally: mock model 8 passed; mock tool server 28
  passed; sign-in 34 passed and 11 skipped (need Keycloak); authorization server 88
  passed; gateway 160 passed; broker 82 passed and 6 skipped (need the hardware
  signer); tools 28 passed. Lint and the documentation check pass. Continuous
  integration runs the same on Python 3.12 and 3.14.
- The two offline checks with the installed Claude Code 2.1.331 passed: the
  text-only profile, and the new MCP check, which listed `mcp__lab__lab_echo` only.
- Live lab, 2026-11-28, from a fresh clone of the final broker code, with the owner
  signing in: six services, the broker in MCP mode, and the real Claude Code
  listing `lab_echo` and not `lab_add`, then printing the model's reply. That run
  also proves the ordinary model path through the broker with the software key,
  and the token exchange for both kinds of token. Only documentation and this
  release's version number have changed since.
- Live lab, 2026-11-27: the test client through the MCP gateway, calling the
  allowed tool and being refused the hidden one.
- Secure Enclave signer, 2026-11-28, from a fresh clone of the release branch with
  the helper built there from the current source. With the helper enabled the
  broker suite ran all its tests, 88 passed and none skipped, the six hardware
  tests against the real Secure Enclave. Then a live run with the owner signing
  in: the broker with `--secure-signer` in the model-only path logged
  `hardware_signer_selected`, `login_succeeded`, `exchange_verified` and
  `invocation_succeeded`, and Claude Code printed `MOCK_OK`. MCP mode together
  with the signer was refused at startup with its message, as designed.
- Not verified for this release: the Bedrock backend, and the refusals of both
  gateways and the broker against running services, which are covered offline
  only. The three checks deferred from 0.2.0 remain deferred.

**Upgrade path.** From 0.2.0, exercised on 2026-11-28 in a throwaway clone: checked
out `v0.2.0`, installed, ran its five suites (8, 34 and 11 skipped, 55, 93, 13 and 6
skipped); switched in place to the release commit, ran `uv sync --locked`, and ran
all six suites, the tools tests, lint, the documentation check and both offline
Claude Code checks. Everything passed with the counts above. The one required
action for a user is to run `uv sync` again, which installs the MCP software kit.
There is no stored data to migrate: an exchange policy written under 0.2.0 loads
unchanged and issues no MCP tokens until `mcp_subjects` is added, which a test
covers. A lab created under 0.2.0 was not started under 0.3.0 as part of this
exercise. No compatibility break is intended or known: every 0.2.0 command and
option works as before, and the new behavior is behind new options.

**Rollback plan.** Nothing is deployed, so a rollback is removing the tag and the
GitHub release. A user who hits a problem can return to `v0.2.0` with
`git checkout v0.2.0` and `uv sync --locked`. The signal would be a documented
command that fails after the update, a model call that worked under 0.2.0 and fails
under 0.3.0, or a secret found in the tagged history. For a defect, the normal
course is a fix and a new release.

**Ship.** The owner approved the ship on 2026-11-28. Commit `e20a832` on `main`,
the merge of the release pull request, was tagged `v0.3.0` after continuous
integration passed on it, and the GitHub release was published with the 0.3.0
changelog section. Nothing is deployed.

**Hygiene pass, after the ship.** The roadmap's five rows all read shipped. The
accepted decisions were checked against the code: 0003 and 0004 match it, and 0001
and 0002 were not touched by this release. Two stale statements were corrected, one
in the MCP gateway concept page and one in the project notes, and one fully shipped
capability in the product file was collapsed to a line. No task folder has leftover
notes, and no task branch remains. Nothing was dropped from the backlog or the debt
register.

## Next action

None. The release is shipped. Next is planning the release after 0.3.0.
