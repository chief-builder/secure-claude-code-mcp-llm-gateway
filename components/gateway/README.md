# Model gateway

This folder also holds the [MCP gateway](README-mcp.md), a separate service with its
own README.

## What it is

The service in front of the model, at `https://127.0.0.1:8082`. It accepts Anthropic
Messages requests, checks the caller's access token and DPoP proof, and forwards the
request to the mock or to Amazon Bedrock. It is the only component that holds
credentials for the model backend. This directory covers Component 4 (token checks
and policy), the gateway side of Component 5 (DPoP proofs, nonces and replay) and
Component 8 (the Bedrock adapter).

## Run it

The [quickstart](../../docs/quickstart.md) creates the gateway's certificate, mock
credential and nonce key (step 2) and starts the mock and the gateway with DPoP
(step 4). The commands below assume its lab paths are loaded, and that Keycloak, the
authorization server and the mock are running. Port 8082 must be free.

### DPoP profile

This is the profile the quickstart starts. The authorization server must also be
running with its `--dpop-nonce-key` option.

```sh
GATEWAY_MOCK_TOKEN="$(cat "$gateway_work/mock.token")" \
  uv run python gateway.py \
  --as-ca "$as_work/tls/ca.pem" \
  --tls-cert "$gateway_work/tls/server.pem" \
  --tls-key "$gateway_work/tls/server.key" \
  --dpop-nonce-key "$gateway_work/dpop/nonce.key" \
  --dpop-replay-dir "$gateway_work/dpop"
```

Exercise it from another terminal with the probe, and sign in with the synthetic
user when the browser opens:

```sh
uv run python lab_invoke.py "$as_work/exchanger" \
  --keycloak-ca "$LAB_TLS_DIR/ca.pem" --as-ca "$as_work/tls/ca.pem" \
  --gateway-ca "$gateway_work/tls/ca.pem" --dpop
```

It prints `component_05_succeeded`. Add `--mcp` to also obtain an MCP token from the
same sign-in and check that this gateway refuses it; that needs the policy's
`mcp_subjects` list (see the
[authorization server README](../oauth-as/README.md#tokens-for-the-mcp-gateway)) and
prints `mcp_token_succeeded` as well. The probe completes each service's nonce
challenge, checks the issued token and its key binding, and makes one JSON and one
streaming call with fresh proofs. The authorization server logs a nonce challenge
and a successful exchange; the gateway logs a nonce challenge and two
`invocation_succeeded` events with different request IDs.

### Bearer profile

In this profile a token works for whoever holds a copy of it. It exists to show
the gateway without the protection, and it has to be asked for by name: started
with neither the DPoP options nor `--allow-bearer`, or with both, the gateway
refuses to start and says so.

To see it, stop the authorization server and the gateway. Start the authorization
server with `--allow-bearer` in place of `--dpop-nonce-key` (see its
[README](../oauth-as/README.md#token-exchange)), and the gateway with
`--allow-bearer` in place of its two DPoP options:

```sh
GATEWAY_MOCK_TOKEN="$(cat "$gateway_work/mock.token")" \
  uv run python gateway.py \
  --as-ca "$as_work/tls/ca.pem" \
  --tls-cert "$gateway_work/tls/server.pem" \
  --tls-key "$gateway_work/tls/server.key" \
  --allow-bearer
```

Then run the probe without `--dpop`. It prints `component_04_succeeded`. Both
services must use the same profile; the gateway refuses to trust an authorization
server whose DPoP setting differs from its own. The Bedrock backend is refused in
this profile.

### Bedrock backend

The Bedrock backend replaces the mock with Amazon Bedrock's Converse API. It needs
the DPoP profile and a routes file, and is meant to run on an AWS host with an
instance role:

```sh
--backend bedrock --bedrock-routes /absolute/path/to/reviewed-routes.json
```

[`bedrock-routes.example.json`](bedrock-routes.example.json) shows the shape of that
file. Its placeholders fail validation on purpose; replace them with a reviewed
model alias, Region, model and IAM resources. The example route is text-only. To
let it carry tool calls, add `"tool_use"` to its `capabilities`. Its `max_output_tokens` is 10,000, the most a route may allow. That
is what the broker's `--text-only` profile has Claude Code ask for and what the AWS
host's route uses; a route that allows less refuses every request Claude Code
sends through that profile. The live deployment, its transport
and its cost plan are described in the
[Component 8 design](../../docs/component-08/design-spec.md). Nothing in this
repository calls AWS unless you start the gateway this way on a host with AWS
credentials.

With the Bedrock backend running, the probe can check that a matched stop sequence
is reported. It asks the model alias `lab-claude-text` to count to ten and stop at
`5`, plainly and as a stream, and prints what each reply said about stopping:

```sh
uv run python lab_invoke.py "$as_work/exchanger" \
  --keycloak-ca "$LAB_TLS_DIR/ca.pem" \
  --as-ca "$as_work/tls/ca.pem" \
  --gateway-ca "$gateway_work/tls/ca.pem" \
  --dpop --stop-sequence-check
```

Both replies should name `5` and the check should end with
`stop_sequence_check_succeeded`. Bedrock's streaming API did not supply the name
when this was checked with Claude Haiku 4.5 in December 2026, so for a stream the
gateway names the sequence itself when the request gave exactly one, as this check
does. It passed against live Bedrock on 2026-12-04.
[`deploy/aws`](../../deploy/aws/bedrock.md) puts the
gateway on an AWS host with that backend and shows the expected output.

The gateway imports modules from `../oauth-as`. On another host, clone the
repository and run `uv sync --locked --no-dev`, which puts that directory on the
import path. If you copy only the `gateway` and `oauth-as` directories into a plain
virtual environment, as the original live run did, start the gateway with
`PYTHONPATH=../oauth-as` or it fails with `No module named 'dpop'`.

### The real Claude Code CLI, offline

This has three modes. The second, `--mcp`, is described in the
[MCP gateway README](README-mcp.md#the-real-claude-code-cli-offline). The third,
`--bedrock-mcp`, is the second with the Bedrock adapter and a stand-in for Bedrock
in place of the mock model; expect `BEDROCK_TOOL_OK`, followed by
`Offline Claude Code MCP check passed with the Bedrock adapter`.

All three also run without anyone starting them: the workflow
[`claude-code.yml`](../../.github/workflows/claude-code.yml) installs the newest
Claude Code and runs them every day and on every push to a branch of this
repository, on Linux, with no account. A pull request from a fork gets no such
run. Its summary page names the version it ran. It is not required for a
merge, because a new Claude Code release can turn it red on a pull request that
did not cause it. A session a person types in, and Claude Code on Windows, are
not part of it
([the whole picture](../../docs/concepts/claude-code-release-check.md)).

With the lab services stopped, this runs the installed Claude Code CLI through the
broker's local listener, the DPoP gateway and the Bedrock adapter, using synthetic
SDK responses. It needs no other servers, no browser and no AWS credentials:

```sh
uv run python manual_claude_check.py
```

Expect the CLI to print `MOCK_OK`, followed by
`Offline Claude Code adapter check passed`. A model-alias warning can appear because
`lab-claude-text` is a synthetic route name.

### Options

| Option | Effect |
|---|---|
| `--as-ca PATH` | Required. The certificate authority to trust for the authorization server, whose signing keys the gateway fetches |
| `--tls-cert PATH`, `--tls-key PATH` | Required. The gateway's own certificate and its key |
| `--dpop-nonce-key PATH`, `--dpop-replay-dir PATH` | DPoP mode: the secret file nonces are made from, and the private folder for the record of used proofs ([the replay stores](../../docs/concepts/replay-stores.md)) |
| `--allow-bearer` | Bearer mode, for comparison only: accept tokens that are not tied to a key. Give this or the two DPoP options, never both |
| `--backend mock` or `--backend bedrock` | Where requests go. Default `mock`. `bedrock` needs the DPoP options |
| `--bedrock-routes FILE` | Required with `--backend bedrock`, and refused without it: the file that names the one Bedrock route |
| `--addresses FILE` | Use the lab addresses in `FILE` in place of the usual ones ([the lab on other addresses](../../docs/other-addresses.md)) |
| `GATEWAY_MOCK_TOKEN` (environment) | Required with the mock backend, not read with Bedrock: the secret the mock model expects |

## Test it

```sh
uv run python -m pytest -q
```

Expect 837 passed: 562 for the model gateway and its probe, and 275 for the MCP gateway. All tests run
offline. The Bedrock tests use injected SDK clients
or the SDK's own stubber with synthetic credentials; they never resolve AWS
credentials or call Bedrock.

## How it works

- [`gateway.py`](gateway.py) — credential parsing, access token validation, the
  cached trust in the authorization server's keys, policy, request limits, and
  forwarding with cancellation and deadlines.
- [`bedrock.py`](bedrock.py) — route validation, translation between Messages and
  Converse for JSON and streaming, error mapping, and the instance-role client.
  When it refuses a reply from Bedrock it logs which check refused; the words are
  listed in [When a request fails](../../docs/concepts/when-a-request-fails.md#why-the-bedrock-adapter-refused).
- [`lab_invoke.py`](lab_invoke.py) — the probe, and the DPoP client the broker reuses.
- [Gateway walkthrough](../../docs/concepts/gateway-walkthrough.md) follows one DPoP
  request through the code.
- Design specs: [Component 4](../../docs/component-04/design-spec.md),
  [Component 5](../../docs/component-05/design-spec.md),
  [Component 8](../../docs/component-08/design-spec.md).

What a refused token looks like in DPoP mode. Every refusal is a 401 whose body says only
"Authentication required"; the name is in the `WWW-Authenticate` header and the event is
in the gateway's log:

| What was presented | `WWW-Authenticate` | Log event |
|---|---|---|
| The token as `Authorization: Bearer` | `DPoP error="invalid_token"` | `authentication_failed` |
| The token with no `DPoP` proof | `DPoP error="invalid_dpop_proof"` | `dpop_rejected` |
| The token with a proof signed by another key | `DPoP error="invalid_dpop_proof"` | `dpop_rejected` |
| A proof that was already used | `DPoP error="invalid_dpop_proof"` | `dpop_rejected` |
| A good proof with a missing or old nonce | `DPoP error="use_dpop_nonce"`, with a fresh `DPoP-Nonce` | `dpop_nonce_required` |

So `invalid_token` means the token itself or the way it was sent, and
`invalid_dpop_proof` means the token was fine and the proof of holding its key was
not. A stolen token fails with the second name. The first four rows were run
against a live host on 2026-12-08. The MCP gateway answers with the same names.

Keep the nonce key and the replay database
(`llm-gateway-request-proof-replay.sqlite3`, in the `--dpop-replay-dir`) together
across restarts. If the replay database is ever lost, replace the nonce key before
serving again, so nonces issued earlier cannot be accepted against empty state.

The broker's `--text-only` profile, used with the Bedrock backend, caps output at
10,000 tokens and turns off thinking, prompt caching and automatic retries. The adapter
strips only empty or disabled feature fields and bounded client metadata; any active
unsupported feature is rejected.

## Limits

- Text and tool calls only. Images, thinking and prompt caching are rejected by
  the Bedrock adapter. Tool use is rejected too unless the route's `capabilities`
  list `tool_use` beside the four in the example file. With it, the adapter
  carries tool definitions, calls and text results; it refuses any `tool_choice`
  other than `{"type": "auto"}`, results that are not text, and more than 16 tools.
  [A tool call through the Bedrock adapter](../../docs/concepts/tool-call-on-bedrock.md)
  shows the translation and every refusal. Proven with the real Claude Code and
  a stand-in for Bedrock (`uv run python manual_claude_check.py --bedrock-mcp`),
  and by a live run on 2026-12-07
  ([record](../../workflow/releases/0.9.0/real-model-tool-call/outcome.md)). On a live host, `lab_invoke.py --dpop
  --tool-check` asks the model for a tool call in both reply forms
  ([the procedure](../../deploy/aws/bedrock.md#a-tool-call-by-a-real-model)).
- One Bedrock route, one request at a time, at most 10,000 output tokens: a
  route file may say less, never more. A reply is also limited to 1 MB as the
  adapter writes it, which is about 8,800 pieces of a streamed reply; a very
  long reply that arrives one word at a time is cut off there with an error.
  The 60 seconds below cut a slow long reply first.
- Request and response bodies are capped at 1 MB, and a call at 60 seconds.
- A streamed Bedrock reply says that a stop sequence matched but not which one;
  an ordinary reply names it. Checked live with Claude Haiku 4.5 in December 2026.
  When Bedrock leaves the name out, the gateway names the sequence itself if the
  request gave exactly one. With several, or the same one twice, it returns
  `stop_sequence: null`.
- The audience and scope are fixed in code. The address is the lab's own unless
  the gateway is started with `--addresses`
  ([other addresses](../../docs/other-addresses.md)).
- No mutual TLS. The live Bedrock run reached the gateway through SSH forwarding.
