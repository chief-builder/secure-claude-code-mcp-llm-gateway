# Release record: 0.12.0

What was decided, what proved this release, and how to undo it.

Status: verifying

**Scope.** The five tasks the release was planned with on 2026-12-10, all shipped,
none slipped: `addresses-as-configuration`, `mcp-departed-caller`,
`bedrock-midstream-throttle`, `output-limit-one-place` and `deck-refresh`. The
owner was shown the list on 2026-12-11 and said to start the release.

**Verification.** On 2026-12-11, on `main` at `6e0dcf4`, the merge of pull request
98. Continuous integration passed on that commit's pull request (twelve lines).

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

## Next action

The upgrade path from `v0.11.0` in a throwaway clone under the home folder, then
the hardware suite against the real Secure Enclave and the sign-in suite with
Keycloak running (both need the owner at the Mac). Then the changelog, the
version in `pyproject.toml`, the rollback plan, and the pull request. The ship
waits for the owner's word.
