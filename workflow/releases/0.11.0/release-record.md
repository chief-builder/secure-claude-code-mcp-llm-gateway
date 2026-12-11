# Release record: 0.11.0

What was decided, what proved this release, and how to undo it.

Status: shipped 2026-12-10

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
list of deliberate mistakes (below). The closing run on AWS used the release
branch at `4e78db0`.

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

- **The closing run on AWS, 2026-12-10.** The owner ran every `aws` command, as
  the lab's AWS user, from scripts built from the guide's blocks by their text.
  The host was created from the release branch at `4e78db0`; the host itself
  reported that commit. The SSH fingerprint from the host's console matched the
  one it answered with. The gateway was switched to Bedrock with tool use
  (Claude Haiku 4.5). On the Mac the broker ran with `--interactive`,
  `--text-only`, `--model lab-claude-text`, MCP mode, and the Secure Enclave
  helper built from the same commit.
  - The owner signed in as `synthetic-employee` at about 21:35 and typed four
    prompts. The model called `lab_echo` and answered at 21:35, 21:40 and
    21:43: eight minutes, past the five a token lasts.
  - The broker logged `login_succeeded`, three `session_renewed`, nine
    `invocation_succeeded` and five `mcp_request_relayed`. On the host: eight
    successful exchanges (two at sign-in, two for each renewal), nine
    `invocation_succeeded` with nine Bedrock `response` lines, and three
    `tool_called` naming `synthetic-gateway-subject-01` and `lab_echo`.
  - The owner left with Ctrl-C twice; the broker ended with exit code 0 and no
    broker or helper process remained. No token and no traceback in the
    broker's log or the three services' logs.
  - One attempt before it ended with `session_failed` and no sign-in: the owner
    did not see the page within five minutes, as has happened before.
  - The owner deleted the stack, and the left-over check printed nothing.
  - Not seen in this run: a refusal of a Bedrock reply, so the new reason words
    were not seen against real Bedrock; the second user; a session ended by a
    failed renewal or by the one-hour limit (the task's local run covers the
    refused renewal, tests cover the hour).
- No verifier pass was made for the release branch: it changes no code a lab
  runs, only one test and one list entry, and both were shown able to fail by
  the deliberate mistakes above.
- Not verified for this release: the three offline checks with Claude Code and
  the hardware suite on the release commit itself (run on earlier commits, as
  said above); any model other than Claude Haiku 4.5; the two checks deferred
  from 0.2.0.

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

**Rollback plan.** Nothing is deployed, so a rollback is removing the tag and
the GitHub release. A user who hits a problem can return to `v0.10.0` with
`git checkout v0.10.0` and `uv sync --locked`, then recreate Keycloak from that
version's realm file (`docker compose down`, start it again) and rebuild the
Secure Enclave helper from that version's source. This direction was not
exercised. Whether 0.10.0's authorization server reads the stored record of
sign-ins that 0.11.0 wrote was not tried: if it does not start, make a new lab
folder with the quickstart, which takes a minute and loses nothing that
matters in a lab. The signal would be a documented command that fails after
the update for a reason the changelog does not give, a session that is not
renewed or that outlives its hour, a broker that leaves a process or an
unusable terminal behind, or a secret found in the tagged history. For a
defect, the normal course is a fix and a new release.

**Ship.** The owner approved the ship on 2026-12-10. The release pull request
(90) was merged after its twelve checks passed; its head was `3f30d78`. The
merge commit `c8cd5eb` on `main` was tagged `v0.11.0` after continuous
integration passed on it (all six jobs), and the GitHub release was published
with the 0.11.0 changelog section, its links pointed at the tag. Nothing is
deployed.

**Hygiene pass, after the ship.** The roadmap's five rows for this release read
shipped. The five accepted decisions were listed; the one this release built,
decision 0005 on renewing sessions, describes the code. The capability map
carries this release's lines as done. The pitfalls in `workflow/PROJECT.md`
were read; this release added several and one more now, on rerunning the list
of deliberate mistakes after changing a line it quotes. Nothing was dropped
from the backlog or the debt register. No task folder of this release holds a
`notes.md`. No task branch remains.

Not done by this pass: the roadmap still shows 0.11.0 as the current release.
Choosing the next release's tasks is release planning.

## Next action

None. The release is shipped. Next is planning the release after it.
