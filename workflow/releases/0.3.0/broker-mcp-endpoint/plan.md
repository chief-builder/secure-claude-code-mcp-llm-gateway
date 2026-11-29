# Plan: broker-mcp-endpoint

Consumes: [spec.md](spec.md)
Status: **approved** (2026-11-27), with the two additions below asked for by the owner

**Design summary.** All the code is in `components/broker/broker.py`. MCP mode is
off unless `--mcp-gateway-ca` is given, and every new code path is reached only
then. The MCP gateway and the authorization server are not changed.

**Changes to existing, accepted broker code.**

- *The local checks become one function.* Today the `Host`, `Origin`, forwarding
  and `DPoP` header checks, the session-secret comparison and the session check
  sit inside the `/v1/messages` handler. They move, unchanged, into a function
  both paths call, so the two paths cannot drift apart. The broker's 13 existing
  tests must pass unmodified.
- *`Session`* gains an optional MCP token. Its expiry is the earlier of the two
  tokens' expiries.
- *`acquire`* asks for the MCP token straight after the model token, from the same
  sign-in, when MCP mode is on.
- *`run`* verifies the MCP token with the same function that verifies the model
  token, given the MCP audience and scope, checks its key binding, and checks the
  MCP gateway's health, all before Claude Code starts.
- *`launch`* writes the configuration file and adds two things to Claude Code's
  arguments in MCP mode: the file's path, and the options that make it report its
  session in a form the broker can read.
- *`main`* gains the option and refuses it together with `--text-only` or
  `--secure-signer`.

**New code.**

- The `/mcp` handler: local checks; a JSON content type; a body of at most 1 MB
  read within 15 seconds, not parsed; at most one value for each of the three MCP
  headers.
- `forward_mcp`: sends the body and those headers to the MCP gateway with the MCP
  token and a fresh proof, under the session's existing lock; retries once on a
  well-formed nonce challenge; reads at most 1 MB back.
- The reply to Claude Code: the gateway's status and body. A 401 or 403 from the
  gateway, or a reply that is not JSON, becomes 502. Of the gateway's headers,
  none is passed on; the broker sets the content type, its own request ID and
  `no-store`.
- Reading Claude Code's report: the tool names it lists and its final reply,
  printed as two lines. If the report cannot be read, the broker says so and
  exits with a failure.

**Details the spec left to the plan.**

- The configuration file is created with owner-only permissions inside the
  session's temporary folder, which is already owner-only and deleted at the end.
- A caller that disconnects mid-request is not detected by the broker on the MCP
  path; the gateway's own 30-second deadline bounds the request. The model path
  keeps its existing disconnect handling.
- The broker's audit lines for MCP are `mcp_gateway_nonce_required`,
  `mcp_gateway_response` and the refusal events, with request IDs only.

**Units.** Each ends in a passing check and its own commit.

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | Move the local checks into one function | The 13 existing tests pass unmodified | **done** |
| 2 | Two tokens: `Session`, `acquire`, verification in `run`, the startup refusals | Tests with a stand-in authorization server and gateways | **done** |
| 3 | The `/mcp` path and `forward_mcp` | Tests for every refusal and for what reaches the gateway, run against the real MCP gateway and SDK mock in-process | **done** |
| 4 | Configuration file, launch arguments, reading the report | Tests with a stand-in for the `claude` program | **done** |
| 4a | A request that offers tools, as Claude Code sends when it has MCP tools, through the broker and LLM gateway to the real mock model | An automated test, run in CI | **done** |
| 4b | An `--mcp` mode for `components/gateway/manual_claude_check.py`: the real `claude` program through the broker's MCP mode, the MCP gateway and the mock tool server, no Keycloak | The check passes and reports the tool list | **done** |
| 5 | Each security check broken in turn | A test fails for each; list in the outcome | **done** |
| 6 | Broker README, MCP gateway README, a diagram of the whole path, decision 0003 note, root README | Documentation check; commands pasted into an interactive shell | **done** |
| 7 | Live run with the owner signing in | The real Claude Code reports `lab_echo` and not `lab_add` | **done** |
| 8 | Verifier agent, then pull request | Acceptance criteria met | **done** (merge awaits the owner) |

**Risks.**

- Claude Code's report format is not a contract. A probe confirmed it today; a
  later version could change it, and the broker would then fail to print the
  summary. The automated tests use a stand-in. Unit 4b makes this cheap to
  check with the real program, without building the lab.
- Offering tools changes what Claude Code sends to the model. Settled by a probe
  on 2026-11-27: the real Claude Code 2.1.331, offered the mock tool server's
  tools, got its answer through the real broker, LLM gateway (DPoP mode) and mock
  model in one process. The request gained a `tools` field with three entries, the
  two MCP tools and a placeholder Claude Code adds, and was still one user
  message. Units 4a and 4b keep this proven: 4a in CI, 4b as a one-command check
  to rerun when Claude Code updates. The tool server's descriptions and schemas
  travel in that request through the LLM gateway, which does not inspect them.
- Unit 1 moves accepted security code. The move is mechanical, and the unmodified
  tests are the proof.
