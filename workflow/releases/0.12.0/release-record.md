# Release record: 0.12.0

What was decided, what proved this release, and how to undo it.

Status: shipped 2026-12-11

**Scope.** The five tasks the release was planned with on 2026-12-10, all shipped,
none slipped: `addresses-as-configuration`, `mcp-departed-caller`,
`bedrock-midstream-throttle`, `output-limit-one-place` and `deck-refresh`. The
owner was shown the list on 2026-12-11 and said to start the release.

**Verification.** On 2026-12-11, on `main` at `6e0dcf4`, the merge of pull request
98. Continuous integration passed on that commit, on its pull request (twelve lines)
and on `main` after the merge. The release branch adds this record, the changelog
and the version number, and changes no code.

- Offline, locally (Python 3.14.7): mock model 27 passed; mock tool server 33
  passed; sign-in 143 passed and 23 skipped (need Keycloak); authorization server
  262 passed; gateway 637 passed; broker 285 passed and 22 skipped (need the
  hardware signer); tools 185 passed. The sign-in, authorization server, gateway
  and broker suites each run a second time inside themselves with a second
  addresses file. Lint, `shellcheck` on the AWS scripts and the documentation
  check pass.
- The three offline checks with the installed Claude Code: the text-only profile
  printed `MOCK_OK`, the MCP check `MOCK_TOOL_OK`, the MCP check with the Bedrock
  adapter and a stand-in for Bedrock `BEDROCK_TOOL_OK`; each ended with exit
  code 0.
- Every model, in the pinned Docker image: 73 checks, 73 as expected. The model
  checking list of deliberate mistakes: 47 of 47 caught. The property tests'
  list: 252 of 252 caught.

- Secure Enclave signer, built from this source with `native/build_signer.py`:
  the broker suite ran all its tests, 307 passed and none skipped, the 22
  hardware tests against the real Secure Enclave. The owner was at the Mac.
- With Keycloak running, the sign-in suite ran all its tests: 166 passed, none
  skipped. Keycloak had been started by 0.11.0's files; the realm file is the
  same in both versions.
- The host rehearsal ran in continuous integration on `6e0dcf4` and passed.
- The headline, addresses from one file, was proven in its task on 2026-12-11
  ([record](addresses-as-configuration/live-run.md)): a second lab on
  `localhost` and six other ports, with the Secure Enclave helper built for its
  file, and a lab with no file. The task merged as pull request 93; the four
  pull requests after it changed the broker's MCP handler, the Bedrock adapter,
  one constant and documents, and the suites above ran on the result.
- The deck, the one binary file this release changes, was read page by page
  before it was committed ([record](deck-refresh/outcome.md)).
- No verifier pass was made for the release branch: it changes no code. Each of
  the four tasks that changed code had its own.
- Not verified for this release: a run on AWS (no task changed anything under
  `deploy/aws`, and the rehearsal passed); a lab on other addresses on the
  release commit itself (run in its task, as said above); real Bedrock, so the
  throttle fix was proven with the AWS library reading recorded bytes and not
  against the service; Linux with Python 3.12 outside continuous integration,
  which runs every suite on 3.12 and 3.14; any model other than the mock; the
  two checks deferred from 0.2.0.

**Upgrade path.** From 0.11.0, exercised on 2026-12-11 in a throwaway clone under
the home folder, with its own lab folder (`LAB_HOME`).

- Checked out `v0.11.0`, installed with `uv sync --locked`, and ran its suites:
  27; 28; 86 and 23 skipped; 257; gateway 620 and 1 skipped; broker 267 and 20
  skipped; tools 185.
- Still on `v0.11.0`: created a lab with its quickstart set-up block and its MCP
  set-up block, pasted into an interactive shell; started Keycloak and the five
  services; built its Secure Enclave helper; ran its broker in MCP mode with
  `--secure-signer`. The owner signed in. It ended with `MOCK_TOOL_OK`, exit 0.
- Switched the clone in place to `6e0dcf4` and ran `uv sync --locked`: no
  dependency changed. All twenty shell blocks of the quickstart and the MCP
  guide are the same, character for character, in the two versions. Keycloak
  was left running as 0.11.0 had started it.
- **The five services start on the lab made under 0.11.0**, keys, certificates,
  policies and stored records included, and answer their health checks. No
  traceback in any log.
- **The helper must be rebuilt, and the broker says so.** With the helper built
  from 0.11.0 the new broker ends before any sign-in, exit 1, with: "The Secure
  Enclave helper was not built for the addresses this broker was started with.
  Build it again: in components/broker run `uv run python
  native/build_signer.py -o .env.native/secure-signer` ...". In 0.11.0 the same
  situation gave no line.
- **After running that command,** the broker in MCP mode with `--secure-signer`
  ended with `MOCK_TOOL_OK`, exit 0; the owner signed in. In the services' logs
  under the new version: two successful exchanges, two `invocation_succeeded`,
  and `discovered`, `tools_listed`, `tool_called`. No token in any log.
- The sign-in suite and the hardware suite above ran in this clone at
  `6e0dcf4`, against this Keycloak and this helper.
- Afterwards the services and Keycloak were stopped, no process of the run
  remained, and the clone and its lab folder were deleted.
- Not exercised: an interactive session in the upgraded lab; a lab that already
  uses an addresses file, which no earlier version could have; an AWS host kept
  from 0.11.0, which does not exist.

What changes on purpose, all in the changelog:

- The Secure Enclave helper answers a new question, which addresses it signs
  for, and the broker asks it before the sign-in. Rebuild the helper.
- Every program takes `--addresses FILE`. Without it nothing changes.
- A throttle that Bedrock sends as the first message of a stream is answered
  429, where it was 502.
- An MCP request whose caller has left is not sent.

**Rollback plan.** Nothing is deployed, so a rollback is removing the tag and
the GitHub release. A user who hits a problem can return to `v0.11.0` with
`git checkout v0.11.0` and `uv sync --locked`, then rebuild the Secure Enclave
helper from that version's source. This direction was not exercised. Nothing a
lab folder holds changed its form in this release, so nothing in it should need
recreating; if a service does not start, make a new lab folder with the
quickstart. A lab started with an addresses file cannot go back: 0.11.0 has
no such option. The signal would be a documented command that fails after the
update for a reason the changelog does not give, a service that puts another
address into a token or a check than its file says, a listener found on an
address other than `127.0.0.1`, or a secret or a local detail found in the
tagged history or in the deck. For a defect, the normal course is a fix and a
new release.

**Ship.** The owner approved the ship on 2026-12-11. The release pull request
(99) was merged after its twelve checks passed; its head was `7ee9403`. The
merge commit `f0b7c78` on `main` was tagged `v0.12.0` after continuous
integration passed on it (all six jobs), and the GitHub release was published
with the 0.12.0 changelog section, its links pointed at the tag. Nothing is
deployed.

**Hygiene pass, after the ship.** The roadmap's five rows for this release read
shipped. The five accepted decisions were listed; the two whose area this
release touched, 0001 on one AWS host and 0003 on MCP through the broker, still
describe the code. The capability map carries this release's line as done; one
line under "Not this" said "fixed loopback addresses" and now says "every
listener on loopback". The pitfalls in `workflow/PROJECT.md` were read; this
release added several, and a rule against putting load on the owner's Mac;
none was dropped. Nothing was dropped from the backlog or the debt register;
this release filed seven lines there. No task folder of
this release holds a `notes.md`. No task branch remains.

Not done by this pass: the roadmap still shows 0.12.0 as the current release.
Choosing the next release's tasks is release planning.

## Next action

None. The release is shipped. Next is planning the release after it.
