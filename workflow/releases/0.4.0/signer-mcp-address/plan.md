# Plan: signer-mcp-address

Consumes: [spec.md](spec.md)

**Design summary.** In `SecureSigner.swift` the set `endpoints` becomes a
dictionary from address to "takes a token":

```swift
let endpoints = ["https://127.0.0.1:8081/token": false,
                 "https://127.0.0.1:8082/v1/messages": true,
                 "https://127.0.0.1:8083/mcp": true]
```

`reply` looks the address up once. No entry: refuse. `true`: the token must be
present and pass today's checks, and its hash goes into the proof. `false`: a
token in the request is refused. This replaces the `hasSuffix("/v1/messages")`
test, so the rule for an address sits next to the address. Nothing else in the
file changes.

In `broker.py` the `parser.error` for `--mcp-gateway-ca` with `--secure-signer`
is deleted. No other broker code changes: `forward_mcp` and `acquire` already use
whichever signer the session holds.

Alternative that lost: add the address to the set and extend the suffix test
with `|| endpoint.hasSuffix("/mcp")`. One line shorter, but the token rule would
stay a guess from the shape of the address, in the one file where a wrong guess
signs something it should not.

No structural choice, so no decision record.

Plan approval is needed: the signer is key-handling code. Approved by the owner on 2026-11-29.

**Units.**

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | Signer: the address table with the MCP gateway's address. Hardware tests: a proof for the MCP address verifies; the MCP address without a token ends the signer; an address that only starts with a listed one ends the signer | Signer built outside the repository; `broker` suite passes with `SECURE_SIGNER_TEST_BINARY` set, no hardware test skipped | **done** |
| 2 | Broker: remove the start-up refusal; the offline test now expects the pair to be accepted and `--text-only` still refused | `broker` suite and linter pass | **done** |
| 3 | Show the checks are tested, each on its own, then restored: MCP address removed from the table; its token flag set to `false`; exact match loosened to a prefix match | A hardware test fails each time; results in `outcome.md` | **done** |
| 4 | Documentation: broker README, signer README, root README Known limitations, `claude-code-to-tool-server.md` with a diagram of the signer's three addresses, capability map | Documentation check passes; no text still says software key only | **done** |
| 5 | All suites and the linter; then the `verifier` agent tries to refute the result | Every suite listed with its counts, offline and hardware named apart | **done** |
| 6 | Live lab run in a fresh clone under the home folder, with `--mcp-gateway-ca` and `--secure-signer`. The owner signs in to Keycloak | Output recorded in `outcome.md` | **done** |
| 7 | Roadmap row to `shipped`, pull request opened, every check line read | Pull request green; merge waits for the owner's word | **done** |

**Risks.**

- The hardware tests need an unlocked screen. If the Mac locks mid-run the signer
  exits by design and the tests fail for that reason; rerun unlocked.
- The live run needs the owner at the browser, and the sign-in often needs a
  second try.
- The signer is not built in CI, so CI cannot catch a Swift mistake. Unit 1's
  local hardware run is the only automated proof; unit 6 is the end-to-end one.
