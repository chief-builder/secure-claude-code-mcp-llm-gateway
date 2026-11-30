# Outcome: signer-mcp-address

Consumes: [spec.md](spec.md), [plan.md](plan.md)
Date: 2026-11-29

## What was built

- **The signer signs for the MCP gateway's address.** In
  `components/broker/native/SecureSigner.swift` the list of addresses is now a
  table of three, each written down with whether its proof carries a token's
  hash. `https://127.0.0.1:8083/mcp` is the new one, and it takes a token. The
  rule is read from the table, no longer worked out from how the address ends.
- **The broker allows the pair.** `--mcp-gateway-ca` with `--secure-signer` is no
  longer refused at start-up. Nothing else in `broker.py` changed, and
  `hardware_signer.py` did not change at all.
- **Documentation.** The broker, signer, MCP gateway and root READMEs, the
  capability map, and a new section with a diagram, "With the hardware key", in
  `docs/concepts/claude-code-to-tool-server.md`.

## Differences from the spec and plan

None in behavior. Nine ways of breaking the signer were tried, not the three the
spec lists, and six refused-address tests were added after verification.

## Decided on the owner's behalf

- The live run used its own lab folder (`LAB_HOME=$HOME/scc-lab-run`, the
  documented override), so the setup block could not overwrite a `lab.env` in the
  default `~/secure-claude-lab`, which this session is not allowed to look into.
- The MCP gateway README gained one paragraph saying `--secure-signer` can be
  added to its broker command.
- The count of hardware tests in the READMEs and in `workflow/PROJECT.md` went
  from 6 to 13.
- A signer that dies mid-request makes the broker answer 500 without an audit
  line. It fails closed, and fixing it changes the broker's local boundary beyond
  the approved plan, so it was filed in the backlog and not fixed here. See
  Verification.

## What was run

On the final code, on this Mac:

| Check | Kind | Result |
|---|---|---|
| `broker` suite with the signer built and `SECURE_SIGNER_TEST_BINARY` set | hardware | 95 passed, none skipped |
| `broker` suite without it | offline | 82 passed, 13 skipped (the hardware tests) |
| `gateway`, `oauth-as`, `mock-mcp`, `mock-llm` suites | offline | 163, 88, 28 and 27 passed |
| `oauth-lab` suite | offline | 34 passed, 11 skipped (need Keycloak) |
| `tools` suite, lint, documentation check | offline | 28 passed; no problems |

The signer was always built outside the repository. It is not built in CI, so
the hardware rows above and the live run below are the only proof of the Swift
change.

Not run on Linux: the change starts no process differently, and the signer is
macOS only.

Live, on one Mac, from a fresh clone of the branch (commit `a5f61f7`) under the
home folder, on 2026-11-29:

1. Quickstart steps 1 to 3 and the setup block from `README-mcp.md`, pasted into
   a default interactive shell. Then Keycloak, the mock model, the authorization
   server, the LLM gateway, the mock tool server and the MCP gateway, each started
   with its documented command, and the health checks.
2. The signer built from the clone with the command in the signer README, to a
   path outside the clone.
3. The broker, started with the command in `README-mcp.md` plus
   `--secure-signer`, with the owner signing in to Keycloak as the synthetic user
   on the first attempt. It ended with exit code 0 and:

```text
MCP tools: mcp__lab__lab_echo
MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}
```

The logs for that run, request IDs removed. The broker:

```text
broker event=hardware_signer_selected
broker event=login_succeeded
broker event=exchange_verified
broker event=mcp_gateway_nonce_required
broker event=mcp_gateway_response
broker event=mcp_request_relayed
broker event=mcp_gateway_response
broker event=mcp_request_relayed
broker event=gateway_nonce_required
broker event=gateway_response
broker event=invocation_succeeded
broker event=mcp_gateway_response
broker event=mcp_request_relayed
broker event=gateway_response
broker event=invocation_succeeded
```

The MCP gateway:

```text
mcp_gateway event=dpop_nonce_required
mcp_gateway event=discovered subject=synthetic-gateway-subject-01
mcp_gateway event=tools_listed subject=synthetic-gateway-subject-01
mcp_gateway event=tool_called subject=synthetic-gateway-subject-01 tool=lab_echo
```

The LLM gateway logged one nonce challenge and two successful calls. The
authorization server logged one nonce challenge and two successful exchanges
from the one sign-in. Every proof in the run was signed by the
helper: both gateways and the authorization server accept only proofs made with
the key the tokens are bound to, and the broker held no other DPoP key.

The live run was at commit `a5f61f7`. What changed afterwards, on the verifier's
findings, was test cases and wording in documents; the signer and the broker are
the code that ran.

Not run live: the screen locking during an MCP session, a user whose rules hide
`lab_echo`, and a refused call.

## Checks shown to be tested

Each change was made to `SecureSigner.swift` on its own, the signer rebuilt, the
hardware tests run, and the file restored. All nine were caught. The first four
were tried before verification. The verifier then found five that no test
caught, six test cases were added, and all nine were run again on the final code.

| Change | Test that failed |
|---|---|
| The MCP address taken off the table | `test_hardware_proofs_and_key_replacement` |
| Its entry changed to "takes no token" | the same, and `test_rejected_helper_requests_end_session` (MCP address without a token) |
| Exact match loosened to "starts with a listed address" | `test_rejected_helper_requests_end_session` (MCP address with `/more` added) |
| The token check skipped for the MCP address | the same two as the second row |
| Upper and lower case treated alike (verifier) | `test_rejected_helper_requests_end_session` (address in upper case) |
| A trailing slash ignored (verifier) | the same test (address with `/` added) |
| A query string ignored (verifier) | the same test (address with `?a=1` added) |
| Match on how the address ends (verifier) | the same test (the address behind another host) |
| A fourth address added, `/v1/messages` on port 8083 (verifier) | the same test (that address) |

Run against the signer as it was on `main`, the changed tests fail. With the broker's start-up refusal put back,
`test_mcp_mode_runs_with_the_hardware_signer` fails.

## Verification

An independent verifier agent built the signer from `main` and from the branch
and sent the same 54 requests to both; they behaved differently only for the
exact address `https://127.0.0.1:8083/mcp`. It ran the broker's 69 MCP tests
with the real hardware signer in place of the software key (all passed), sent
ten MCP and ten model requests at once through the broker with the real signer
(all answered, about 6 ms a proof), and made eleven changes of its own to the
signer. It could not make the signer sign for another address or leave out a
token's hash. It did find the following.

1. *Loosened matching that no test caught:* the five changes marked "verifier"
   above. The code was right; the tests would not have noticed a later mistake.
   Six refused-address cases were added.
2. *"The broker holds no private key" was false.* It holds the exchange client's
   key. The diagram and text now say "no DPoP private key".
3. *A dead signer during an MCP request gives a bare 500 with no audit line.* The
   software key cannot fail at that point; the hardware signer can. Nothing is
   sent to the MCP gateway and the broker ends the session within a moment. The
   model path has the same weakness from before this task, and there the log
   also says `invocation_succeeded`. Not fixed here; filed in the backlog.

Not verified by anyone: that the new Mermaid diagram renders on GitHub.
