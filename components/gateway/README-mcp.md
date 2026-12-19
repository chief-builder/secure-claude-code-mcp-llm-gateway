# MCP gateway

## What it is

The service that stands between a caller and an MCP tool server. It accepts only a
DPoP-bound MCP token from the lab's authorization server, decides for each user
which tools they may see and call, and forwards an allowed call with its own
credential. It lives in this folder beside the [LLM gateway](README.md) and shares
that gateway's token and proof checks, but runs as a separate process with
separate credentials. [The MCP gateway, step by step](../../docs/concepts/mcp-gateway.md)
shows the path of a call in diagrams.

Claude Code reaches it through the [broker](../broker/README.md), which holds the
token and key that Claude Code cannot.
[From Claude Code to a tool server](../../docs/concepts/claude-code-to-tool-server.md)
shows that whole path.

## Run it

Complete steps 1 to 5 of the [quickstart](../../docs/quickstart.md) first, so
Keycloak, the mock model, the authorization server and the LLM gateway are running
and `lab.env` exists. Ports 8083 and 8767 must be free.

In a terminal with the paths loaded, create what the MCP gateway needs. This makes
a certificate, a nonce key, a credential shared with the mock tool server, and a
tool policy. The policy says that the mock tool server owns the tools `lab_echo`
and `lab_add`, and allows `synthetic-employee` the tool `lab_echo`, and
`synthetic-analyst` both. It also adds both users to the
authorization server's list of users who may have MCP tokens.
[Two users, one set of services](../../docs/concepts/two-users.md) has the picture.

```sh
(
  set -eu
  cd "$repo"
  mcp_work="$(mktemp -d "$(dirname "$as_work")/mcp.XXXXXX")"
  sh components/oauth-lab/make-lab-tls.sh "$mcp_work/tls"
  umask 077
  mkdir -m 700 "$mcp_work/dpop"
  uv run python -c 'import secrets,sys; sys.stdout.buffer.write(secrets.token_bytes(32))' \
    > "$mcp_work/dpop/nonce.key"
  uv run python -c 'import secrets; print(secrets.token_urlsafe(32))' > "$mcp_work/upstream.token"
  printf '{"servers": {"mock": ["lab_echo", "lab_add"]}, "tools": {"synthetic-gateway-subject-01": ["lab_echo"], "synthetic-gateway-subject-02": ["lab_echo", "lab_add"]}}' \
    > "$mcp_work/tool-policy.json"
  uv run python - "$as_work/exchange-policy.json" <<'PY'
import json
import sys
from pathlib import Path

path = Path(sys.argv[1])
policy = json.loads(path.read_text())
policy["mcp_subjects"] = list(policy["subjects"])
path.write_text(json.dumps(policy))
PY
  printf 'export mcp_work=%q\n' "$mcp_work" >> "${LAB_HOME:-$HOME/secure-claude-lab}/lab.env"
  echo "MCP lab created"
)
```

The authorization server reads its policy at startup. Press Ctrl-C in its terminal
and start it again with the same command as in the quickstart.

Open two more terminals and load the paths in each, as the quickstart describes;
`lab.env` now also sets `mcp_work`.

**Mock tool server**

```sh
cd "$repo/components/mock-mcp"
MOCK_MCP_TOKEN="$(cat "$mcp_work/upstream.token")" uv run python mock_mcp.py
```

**MCP gateway**

```sh
cd "$repo/components/gateway"
MCP_GATEWAY_UPSTREAM_TOKEN="$(cat "$mcp_work/upstream.token")" \
  uv run python mcp_gateway.py \
  --as-ca "$as_work/tls/ca.pem" \
  --tls-cert "$mcp_work/tls/server.pem" \
  --tls-key "$mcp_work/tls/server.key" \
  --dpop-nonce-key "$mcp_work/dpop/nonce.key" \
  --dpop-replay-dir "$mcp_work/dpop" \
  --tool-policy "$mcp_work/tool-policy.json"
```

In another terminal, reload the paths and check it is up. The second command shows
the metadata it publishes, which needs no credential:

```sh
. "${LAB_HOME:-$HOME/secure-claude-lab}/lab.env"
curl --fail --silent --cacert "$mcp_work/tls/ca.pem" https://127.0.0.1:8083/health && echo
curl --fail --silent --cacert "$mcp_work/tls/ca.pem" \
  https://127.0.0.1:8083/.well-known/oauth-protected-resource/mcp && echo
```

Then run the test client. It opens the Keycloak sign-in page; sign in as
`synthetic-employee` with the password `synthetic-local-only`. The test client
expects that user's one tool. If the browser is still signed in as
`synthetic-analyst`, no form appears and the check fails with `Unexpected MCP tool
list`: [sign out first](../../docs/concepts/two-users.md#being-the-second-user-on-one-mac).

```sh
cd "$repo/components/gateway"
uv run python lab_invoke.py "$as_work/exchanger" \
  --keycloak-ca "$LAB_TLS_DIR/ca.pem" \
  --as-ca "$as_work/tls/ca.pem" \
  --gateway-ca "$gateway_work/tls/ca.pem" \
  --dpop --mcp --mcp-gateway-ca "$mcp_work/tls/ca.pem"
```

It prints three lines:

```text
component_05_succeeded
mcp_token_succeeded
mcp_gateway_succeeded
```

The last line means that, with an MCP token from the same sign-in, the client
discovered the gateway, was shown `lab_echo` and not `lab_add`, called `lab_echo`
and got its text back, and was refused `lab_add` as an unknown tool. The gateway's
terminal shows a line for each, naming the user and, for the allowed call, the tool.

Now run Claude Code itself through the broker. This is the quickstart's last
command with one more option. Sign in again when the browser opens.

```sh
cd "$repo/components/broker"
uv run python broker.py "$as_work/exchanger" \
  --keycloak-ca "$LAB_TLS_DIR/ca.pem" \
  --as-ca "$as_work/tls/ca.pem" \
  --gateway-ca "$gateway_work/tls/ca.pem" \
  --mcp-gateway-ca "$mcp_work/tls/ca.pem"
```

After the broker's log lines, it ends with:

```text
MCP tools: mcp__lab__lab_echo
MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}
```

The first line is the list of MCP tools Claude Code itself reported: `lab_echo`,
which the policy allows, and not `lab_add`, which the tool server also has. The
second is the model's reply. The mock model, offered `lab_echo`, asks for it;
Claude Code calls it through the broker and this gateway; and the mock model's
reply repeats what the tool returned. The MCP gateway's terminal shows
`discovered`, `tools_listed` and `tool_called` for the synthetic user, the last
naming `lab_echo`.
[How a tool call works](../../docs/concepts/claude-code-to-tool-server.md#how-a-tool-call-works)
has the picture.

To hold the DPoP key in the Secure Enclave instead, build the helper as the
[signer README](../broker/native/README.md) describes and add its
`--secure-signer` option to the same command. The output is the same; the
broker's first log line is then `hardware_signer_selected`.

To stop, press Ctrl-C in both terminals. To delete what the first block created,
in a terminal with the paths loaded:

```sh
rm -rf "$mcp_work"
```

## Test it

```sh
uv run python -m pytest -q tests/test_mcp_gateway.py tests/test_mcp_gateway_properties.py
```

Expect 106 passed. All tests run offline, against the SDK-built
[mock tool server](../mock-mcp/README.md) in the same process and against
hand-made stand-ins for malformed replies.

### The real Claude Code CLI, offline

With the lab services stopped, this runs the installed Claude Code through the
broker's MCP mode, both gateways, the mock model and the mock tool server, all in
one process. It needs no Keycloak, no browser and no certificates, and takes a few
seconds. Run it after a Claude Code update to see whether anything the lab relies
on has changed:

```sh
uv run python manual_claude_check.py --mcp
```

It ends with `MCP tools: mcp__lab__lab_echo`, the model's reply carrying the
tool's result (`MOCK_TOOL_OK — lab_echo returned: …`), and
`Offline Claude Code MCP check passed`. The MCP gateway's `tool_called` line is
among the log lines before them.

## How it works

- [`mcp_gateway.py`](mcp_gateway.py). The request handler, `mcp`, runs the checks
  in a fixed order and forwards nothing until all pass: no `Origin` header; one
  DPoP credential; a valid MCP token; a valid proof with a current nonce; the lab
  client and the `mcp:invoke` scope; headers that agree with the body
  (`read_request`); the proof recorded against replay; then the per-tool rule.
- The token, proof and replay checks are imported from [`gateway.py`](gateway.py)
  and the authorization server's folder. They are the same code the LLM gateway
  runs, given a different audience and scope.
- `upstream_request` builds the tool server's request from named fields only, and
  `complete_result` accepts back only a complete result.
- The tool policy is a JSON file with two fields, read once at startup by
  `load_tool_policy`: `servers` names the tools each tool server owns, and `tools`
  names each user's tools by their mapped identity. A tool with two owners, or a
  user's tool with none, stops the gateway at start.
- [The MCP gateway, step by step](../../docs/concepts/mcp-gateway.md), with
  diagrams, and
  [the design decision](../../workflow/decisions/0003-mcp-through-the-broker-with-its-own-tokens.md).

## Limits

- Tools only, and one tool server. Prompts, resources, subscriptions, tasks,
  streamed replies and requests for user input are refused.
- An ordinary MCP client cannot use it directly; Claude Code reaches it through the
  broker. It requires a DPoP-bound token and proof,
  where the MCP specification's own model is a bearer token, and the lab's
  authorization server has no sign-in page for such a client. The metadata is
  published because the specification requires it.
- Tool descriptions, argument schemas and tool results come from the tool server
  and are relayed as received. The gateway checks their shape, not their wording,
  so a tool server's text, including its error messages, reaches the caller and
  the model. Only tool servers you trust belong behind it.
- A tool server may send its tool list in pages. The gateway fetches every page
  for every `tools/list` and replies with one list, so the reply does not show how
  many tools were hidden. It keeps no copy, so a longer list takes longer, and a
  caller who measures time can guess that a tool server has many tools, though not
  which or how many. A list of more than 20 pages, or more than 1 MB in all, is
  refused. A `tools/list` request that carries a page marker (`cursor`) is refused,
  because the gateway never hands one out.
- A tool the policy names but the tool server does not have is forwarded, and the
  caller sees the tool server's own error.
- Tools that ask for an argument to be copied into an `Mcp-Param` header are not
  supported; the gateway does not forward those headers.
- The policy is read once at startup, and it has no rules about a tool's arguments.
- A user the policy does not name is a valid caller with no tools.
- The audit log is the only record of who called which tool, since the tool server
  sees only the gateway's credential. It records the user's mapped identity and the
  name of an allowed tool, never arguments or results.
- The tool server is reached over plain HTTP on loopback with a shared secret.
- DPoP only. It will not start without a nonce key and a replay folder.
