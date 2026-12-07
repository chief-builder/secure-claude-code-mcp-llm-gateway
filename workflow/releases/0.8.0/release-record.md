# Release record: 0.8.0

What was decided, what proved this release, and how to undo it.

Status: shipped 2026-12-07

**Scope.** Eight tasks shipped: the two verification skills with their first
runs, `verify-properties` and `verify-tlaplus`, and six fixes for what they
found: `sampling-value-overflow`, `unplanned-error-kinds`, `bedrock-lock-leak`,
`audit-success-after-disconnect`, `broker-infinity-rewrite` and
`sign-in-replay-per-token`. Two planned lines were not done, both by the
owner's decision on 2026-12-06: `verify-lean` was skipped, and
`relay-unnamed-tool-call` was accepted as a known limitation without a fix.
The owner asked for the release to be cut on 2026-12-07 with all eight merged,
which is taken as approval of that scope.

**Verification.** On 2026-12-07, on the release commit `1a26119`: the last
task's merge plus the version number and the changelog.

- Offline, locally (Python 3.14.7): mock model 27 passed; mock tool server 28
  passed; sign-in 34 passed and 13 skipped (need Keycloak); authorization
  server 251 passed; gateway 362 passed; broker 156 passed and 15 skipped (need
  the hardware signer); tools 185 passed. Lint, `shellcheck` on the AWS scripts
  and the documentation check pass. No test is marked as expected to fail.
- The property tests' deliberate changes to the code: 142 mutants, 142 caught.
  The model checking list: 12 mutants, 12 caught.
- Every model, in the pinned Docker image: 51 checks, 51 as expected.
- The host rehearsal, `bash deploy/aws/rehearse.sh`, in a local container:
  `REHEARSAL PASSED` both times, 667 checks in all, the same count as for
  0.7.0.
- The two offline checks with the installed Claude Code 2.1.337 passed: the
  text-only profile, and the MCP check, which listed `mcp__lab__lab_echo` and
  printed the `MOCK_TOOL_OK` reply. The same Claude Code version as at the
  last release.
- Secure Enclave signer, built from the release commit to a path outside the
  repository: the broker suite ran all its tests, 171 passed and none skipped,
  the 15 hardware tests against the real Secure Enclave.
- With Keycloak running in the live lab below, the sign-in suite ran all its
  tests: 47 passed, none skipped.
- On Linux with Python 3.12: each fix's suites were run in a `python:3.12-slim`
  container in its own task, and continuous integration runs every suite on
  3.12 and 3.14. Not run again in a container for the release commit, which
  adds the version number and the changelog only.
- The live local lab for the release is the run under "Upgrade path". Two
  further live runs were done in the tasks, each from a fresh lab made with
  the current quickstart:
  [the disconnect fix](audit-success-after-disconnect/outcome.md) on
  2026-12-06 and [the sign-in fix](sign-in-replay-per-token/outcome.md) on
  2026-12-07.
- Not verified for this release: the AWS host, which was not created (the
  template and the host's set-up script are unchanged since 0.7.0, byte for
  byte, and the rehearsal passed; the components the host runs did change);
  Bedrock, whose adapter changed in three places and was tested offline only;
  the second user in a live run; a second ID token for one sign-in from a real
  Keycloak, which this Keycloak does not issue; a client leaving early in a
  live run; and the items each task's record lists as not checked. The two
  checks deferred from 0.2.0, and the local-lab half of the third, remain
  deferred.

**Upgrade path.** From 0.7.0, exercised on 2026-12-07 in a throwaway clone
under the home folder.

- Checked out `v0.7.0`, installed with `uv sync --locked`, and ran its suites:
  27; 28; 34 and 13 skipped; 111; 260; 135 and 15 skipped; tools 185.
- Still on `v0.7.0`, created a lab with its quickstart set-up block and its MCP
  set-up block, pasted into an interactive shell.
- Switched in place to the release commit and ran `uv sync --locked`. It
  changed the project's own version and added `hypothesis` and the one package
  it needs, `sortedcontainers`. Nothing else was added, removed or changed.
  Then all six suites and the tools tests, with the counts above.
- **A lab created under 0.7.0 keeps working.** With that lab's keys,
  certificates and policies and the services run under 0.8.0, Keycloak started
  from 0.8.0's realm file, and the broker in MCP mode with `--secure-signer`,
  signed in as `synthetic-employee`: it ended with `MCP tools:
  mcp__lab__lab_echo` and `MOCK_TOOL_OK`, exit code 0. The authorization server
  logged two successful exchanges; the model gateway two `invocation_succeeded`;
  the MCP gateway `discovered`, `tools_listed` and `tool_called` under
  `synthetic-gateway-subject-01`. No traceback in any log.
- The first attempt at that sign-in did not complete: the broker ended with
  `session_failed` and nothing reached the authorization server. The second
  attempt is the run above. The cause of the first was not found; the owner
  had asked for it to be run again.
- Every documented block of the quickstart and of the MCP gateway's README is
  identical in the two versions, and so is the Secure Enclave signer's source.

Nothing that worked in the lab under 0.7.0 stops working. What changes on
purpose, all in the changelog:

- `invocation_succeeded` now means the caller got the whole response; a caller
  that left before the last piece is logged as `client_disconnected`. Intended
  by `audit-success-after-disconnect`.
- A request with an inline system message and a number too large for a float
  is refused by the broker, with the event `unsupported_number`, where the
  gateway refused it. Intended by `broker-infinity-rewrite`.
- The authorization server keeps a sign-in's record for 10 hours where it kept
  it for about a minute, and the realm file states the session length.
  Intended by `sign-in-replay-per-token`. A replay database written by 0.7.0 is
  read as it is; its old rows have long expired.
- Four inputs that got a 500 or a traceback get the planned refusal. Intended
  by `sampling-value-overflow` and `unplanned-error-kinds`.

**Rollback plan.** Nothing is deployed, so a rollback is removing the tag and
the GitHub release. A user who hits a problem can return to `v0.7.0` with
`git checkout v0.7.0` and `uv sync --locked`. A lab folder made under 0.8.0
works there too: no file a lab holds changed format; this direction was not
exercised. The signal would be a documented command that fails after the
update, a model or tool call that worked under 0.7.0 and fails under 0.8.0 for
a reason the changelog does not give, a complete response logged as
`client_disconnected`, a first exchange of a new sign-in refused as a replay,
or a secret found in the tagged history. For a defect, the normal course is a
fix and a new release.

**Ship.** The owner approved the ship on 2026-12-07. Commit `66b1b76` on
`main`, the merge of the release pull request, was tagged `v0.8.0` after
continuous integration passed on it (all six jobs), and the GitHub release was
published with the 0.8.0 changelog section. Its content is the verified commit
`1a26119` plus this record. Nothing is deployed.

**Hygiene pass, after the ship.** The roadmap's eight rows all read shipped,
and the two lines not done say so with the owner's decision. The four accepted
decisions were listed; none is touched by this release, which changed no
boundary and no deployment. The capability map already carried this release's
lines under "Verification evidence": two done, the Lean proof not planned. The
pitfalls in `workflow/PROJECT.md` were read; this release added one, about the
web server's "disconnected" answer, and none is out of date. No task left
working notes behind, and no task branch remains. Nothing was dropped from the
backlog or the debt register; this release added backlog lines for what the
two methods and the verifiers found and nobody fixed: the MCP gateway's 500 on
a deeply nested reply, the connection to the model server that can stay taken,
the broker's 500 on a deeply nested body, the orders of events not modelled,
and the parsers left out of the property tests.

Left with the owner: nothing new. From 0.7.0, the lab's AWS user and the bills
are still as that record left them.

## Next action

None. The release is shipped. Next is planning the release after 0.8.0; the
roadmap's tentative list starts with tool use in the Bedrock adapter.
