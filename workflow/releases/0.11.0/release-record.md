# Release record: 0.11.0

What was decided, what proved this release, and how to undo it.

Status: verifying

**Scope.** The five tasks the release was planned with on 2026-12-09, all shipped,
none slipped: `signer-keycloak-endpoint`, `broker-token-refresh`,
`bedrock-rejected-reason`, `signer-invalid-json-close` and
`hardware-proof-nonblocking`. The owner was shown the list on 2026-12-10 and said
to start the release. The release was planned to close with a live run on AWS in
which an interactive session lasts longer than five minutes; that run is part of
the verification below.

**Verification.** On 2026-12-10, on `main` at `a177274`, the merge of pull request
89. Continuous integration passed on that commit. The release branch adds this
record, the changelog, the version number, one test and an updated entry in the
list of deliberate mistakes (below). Still to do: the closing run on AWS.

- Offline, locally (Python 3.14.7): mock model 27 passed; mock tool server 28
  passed; sign-in 86 passed and 23 skipped (need Keycloak); authorization server
  257 passed; gateway 621 passed; broker 263 passed and 20 skipped (need the
  hardware signer); tools 185 passed. Lint, `shellcheck` on the AWS scripts and
  the documentation check pass.
- Secure Enclave signer, built from this source: the broker suite ran all its
  tests, 283 passed and none skipped, the 20 hardware tests against the real
  Secure Enclave. Run at `765f2fa`, the last commit of pull request 89, whose
  files are the same as `a177274`.
- With Keycloak running from this release's realm file, the sign-in suite ran all
  its tests: 109 passed, none skipped.
- The three offline checks with the installed Claude Code: the text-only profile
  printed `MOCK_OK`, the MCP check `MOCK_TOOL_OK`, the MCP check with the Bedrock
  adapter and a stand-in for Bedrock `BEDROCK_TOOL_OK`. Run at `56b364f`; only
  documents and tests changed after it.
- On Linux with Python 3.12 in a `python:3.12-slim` container: the broker suite
  (263 passed, 20 skipped) at the last commit of pull request 89, and the
  gateway suite (620 passed, 1 skipped) at the last code commit of pull request
  87. Continuous integration runs every suite on 3.12 and 3.14.
- Every model, in the pinned Docker image: 73 checks, 73 as expected. The model
  checking list of deliberate mistakes: 47 of 47 caught.
- The property tests' list of deliberate mistakes: 214 of 215 caught on the first
  run. **Found by these checks and fixed:** one entry, `V-RELAY-b`, quoted lines
  that `hardware-proof-nonblocking` had changed, so it could not be applied; that
  task did not rerun the list. Brought up to date, it was no longer caught: it
  takes out the broker's check of the session before an MCP request, and since
  that task a second check, made when the proof arrives, stops the request as
  well. What the first check still does alone is keep a signer that has failed
  from being asked again by a request that was waiting its turn. A test of that
  was added (four cases), the entry now runs it, and a new entry, `V-RELAY-b2`,
  takes out the second check. Both are caught: 216 of 216.
- The host rehearsal ran in continuous integration on `a177274` and passed.
- The headline, a session renewed for up to an hour, was proven in its task on
  2026-12-10 at `acdedd1` ([record](broker-token-refresh/live-run.md)): locally,
  with the Secure Enclave helper, two sessions and four renewals. The closing run
  on AWS repeats it on the release's code with a real model.

**Upgrade path.** From 0.10.0, exercised on 2026-12-10 in a throwaway clone under
the home folder, with its own lab folder (`LAB_HOME`).

- Checked out `v0.10.0`, installed with `uv sync --locked`, and ran its suites:
  27; 28; 34 and 13 skipped; 251; gateway 577 and 1 skipped; broker 175 and 15
  skipped; tools 185.
- Still on `v0.10.0`: created a lab with its quickstart set-up block and its MCP
  set-up block, pasted into an interactive shell; started Keycloak and the five
  services; built its Secure Enclave helper; ran its broker in MCP mode with
  `--secure-signer`. The owner signed in. It ended with `MOCK_TOOL_OK`, exit 0.
  So the lab had been used, and the authorization server's record of used
  sign-ins existed in its 0.10.0 form.
- Switched the clone in place to `a177274` and ran `uv sync --locked`: no
  dependency changed. All suites: 27; 28; 86 and 23 skipped; 257; gateway 620 and
  1 skipped; broker 263 and 20 skipped; tools 185. The service commands in the
  two versions' documents are identical. Keycloak was left running as 0.10.0
  had started it.
- **The five services start on the lab made under 0.10.0**, keys, certificates,
  policies and stored records included. No traceback in any log.
- **The helper must be rebuilt.** With the helper built from 0.10.0 the new broker
  ends at once: `session_failed`, exit 1, and no line that says why. The old
  helper refuses to sign for Keycloak's address, which the sign-in now asks of
  it. The changelog says to rebuild.
- **With the helper rebuilt and Keycloak still from 0.10.0's realm file, a
  fixed-prompt run works:** `MOCK_TOOL_OK`, exit 0. The browser still held the
  sign-in.
- **An interactive session against that Keycloak is refused with a line that says
  what to do:** "Keycloak issued no refresh token ... run `docker compose down`,
  start Keycloak again, then start the broker again." Exit 1, nothing started.
- **After doing what the line says,** the sign-in suite passed with its live
  tests (above), and the broker in MCP mode with `--secure-signer` ended with
  `MOCK_TOOL_OK`, exit 0; the owner typed the sign-in. One attempt before it
  ended with `session_failed` and no sign-in: the owner saw no page in time, as
  has happened before. In the services' logs for the two successful runs under
  the new version: four exchanges, four `invocation_succeeded`, and twice
  `discovered`, `tools_listed`, `tool_called`. No token in any log.
- Not exercised: an interactive session in the upgraded local lab (the task's
  live run and the closing run on AWS cover an interactive session), and an AWS
  host kept from 0.10.0, which does not exist.

What changes on purpose, all in the changelog:

- The Secure Enclave helper signs for a fourth address, Keycloak's. Rebuild it.
- Keycloak's realm file changed: a sign-in lasts one hour where it lasted ten,
  refresh tokens are issued, used once and bound to the session's key. A Keycloak
  container made before the update is recreated.
- The authorization server accepts each ID token once, where it accepted each
  sign-in once per target, and counts one hour per sign-in and key.
- A broker whose helper answers badly now ends at once.

**Rollback plan.** Not yet written.

**Ship.** Not approved yet.

## Next action

The closing run on AWS with the owner: an interactive session that lasts longer
than five minutes, the host created from the release branch. Then the changelog,
the version number, the rollback plan and the owner's approval of the ship.
