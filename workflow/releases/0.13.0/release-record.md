# Release record: 0.13.0

What was decided, what proved this release, and how to undo it.

Status: shipped 2026-12-12

**Scope.** The four tasks the release was planned with on 2026-12-11, all
shipped, none slipped: `shape-windows-support`, `bedrock-model-not-ready`,
`manual-check-with-addresses` and `default-policy-other-addresses`. Two changes
to documents landed beside them: the videos cut again with three added (pull
request 105) and the README corrected and shortened (pull request 106). The
release holds no Windows code; it holds the decision of how Windows will be
done. The owner was shown what is in and what is not on 2026-12-12 and said to
start the release.

**Verification.** On 2026-12-12, on `main` at `f4c2223`, the merge of pull
request 107. Continuous integration passed on that pull request (twelve lines).
The release branch adds this record, the changelog, the version number, four
corrected counts in the sign-in README and one backlog line, and changes no code.

Since 0.12.0 the code outside tests changed in three files, 31 lines in all:
`components/gateway/bedrock.py`, `components/gateway/manual_claude_check.py` and
`components/oauth-as/app.py`.

- Offline, locally (Python 3.14.7): mock model 27 passed; mock tool server 33
  passed; sign-in 143 passed and 23 skipped (need Keycloak); authorization server
  267 passed; gateway 660 passed; broker 285 passed and 22 skipped (need the
  hardware signer); tools 185 passed. Lint, `shellcheck` on the AWS scripts and
  the documentation check pass.
- The three offline checks with the installed Claude Code 2.1.337: the text-only
  profile printed `MOCK_OK`, the MCP check `MOCK_TOOL_OK`, the MCP check with the
  Bedrock adapter and a stand-in for Bedrock `BEDROCK_TOOL_OK`; each ended with
  exit code 0. One of this release's fixes is to this script.
- Every model, in the pinned Docker image: 73 checks, 73 as expected. The model
  checking list of deliberate mistakes: 47 of 47 caught. The property tests'
  list: 253 of 253 caught, one more than in 0.12.0.

- Secure Enclave signer, built from this source with `native/build_signer.py`:
  the broker suite ran all its tests, 307 passed and none skipped, the 22
  hardware tests against the real Secure Enclave. The owner was at the Mac.
- With Keycloak running, started by this version's files with a throwaway
  certificate folder: the sign-in suite ran all its tests, 166 passed and none
  skipped, in five whole runs.
- **Two other whole runs failed, both the first run after Keycloak had just
  started.** The first had 2 failures, in one test of a refresh without a valid
  proof; its output was not kept, and the two passed when run alone a minute
  later. Keycloak was then recreated and the suite run as soon as it answered:
  1 failure, another test, `httpx.ReadTimeout` after the test's five-second
  limit. A freshly started Keycloak answers its first requests slowly; nothing
  in this release touches the sign-in or these tests, and the same suite passed
  five times once Keycloak was warm. Filed in the backlog as
  `keycloak-live-tests-cold-start`.
- Each of the three tasks that changed code had its own verifier pass, answered
  in its record. No verifier pass was made for the release branch: it changes no
  code.
- Not verified for this release: the host rehearsal on the release commit
  outside continuous integration, where it passed; a run on AWS (nothing under
  `deploy/aws` changed); real Bedrock, so the "model not ready" fix is proven
  with the AWS library reading a stand-in reply and not against the service; a
  lab on other addresses beyond the suites' own second run and the check
  script's runs in its task; Linux with Python 3.12 outside continuous
  integration; any model other than the mock; the videos, which the owner
  watched and this release's checks did not; the two checks deferred from 0.2.0.

**Upgrade path.** From 0.12.0. By the owner's choice on 2026-12-12 it was read
from the difference between the two versions and not exercised in a lab.

- The Secure Enclave helper's source (`components/broker/native`), the
  dependencies (`pyproject.toml` apart from the version, `uv.lock` apart from
  the version), `docs/quickstart.md`, `components/gateway/README-mcp.md` and
  everything under `deploy/aws` are the same in `v0.12.0` and `f4c2223`. So no
  rebuild, no new install and no changed command.
- Nothing a lab folder holds changed its form: no key, certificate, policy or
  stored record is read differently.
- Not exercised: a lab made under 0.12.0 started under this version, and a
  broker run in it. That is the weaker of the two kinds of evidence, and the
  three behaviours below are the whole of what a lab would see differently.

What changes on purpose, all in the changelog:

- Bedrock's "model not ready" refusal is answered 429, where it was 502.
- `manual_claude_check.py` takes `--addresses FILE` and stops with exit code 2
  on an argument it does not know, where it ran the text-only check.
- The authorization server started with another Keycloak address and without
  `--exchange-policy` stops at once with exit code 2 and its own message, where
  it stopped a little later with exit code 3 and a general one. A script that
  looked for exit code 3 would see the difference; none in the repository does.

**Rollback plan.** Nothing is deployed, so a rollback is removing the tag and
the GitHub release. A user who hits a problem can return to `v0.12.0` with
`git checkout v0.12.0` and `uv sync --locked`; the helper and the lab folder
need nothing, being the same in both. This direction was not exercised. The
signal would be a documented command that fails after the update for a reason
the changelog does not give, a 429 from the gateway where the model service
reported something else, or a secret or a local detail found in the tagged
history or in the videos. For a defect, the normal course is a fix and a new
release.

**Ship.** The owner approved the ship on 2026-12-12. The release pull request
(108) was merged after its twelve checks passed; its head was `5805772`. The
merge commit `b18d3db` on `main` was tagged `v0.13.0` after continuous
integration passed on it (all six jobs), and the GitHub release was published
with the 0.13.0 changelog section, its links pointed at the tag. Nothing is
deployed.

**Hygiene pass, after the ship.** The roadmap's four rows for this release read
shipped. The six accepted decisions were listed; the one this release wrote,
0006 on Windows laptops, is the only one whose area it touched. The capability
map carries Windows laptops as planned, with what is not planned. Two pitfalls
were added to `workflow/PROJECT.md`, both met in this release: the live Keycloak
tests on a freshly started Keycloak, and the AWS library's `Stubber`; none was
dropped. Two lines left the backlog during the release by the owner's word, the
reworded set-up message and the videos; this pass dropped none. The release
filed six lines there, the two Windows build tasks among them. No task folder of
this release holds a `notes.md`. No task branch remains.

Not done by this pass: the roadmap still shows 0.13.0 as the current release.
Choosing the next release's tasks is release planning.

## Next action

None. The release is shipped. Next is planning the release after it.
