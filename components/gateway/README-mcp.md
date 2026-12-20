# MCP gateway

## What it is

The service that stands between a caller and MCP tool servers. It accepts only a
DPoP-bound MCP token from the lab's authorization server, decides for each user
which tools they may see and call, and forwards an allowed call with its own
credential. It stands in front of the lab's mock tool server and, if you add it,
[GitHub's](#add-githubs-tool-server), and shows the tools of both as one list. It lives in this folder beside the [model gateway](README.md) and shares
that gateway's token and proof checks, but runs as a separate process with
separate credentials. [The MCP gateway, step by step](../../docs/concepts/mcp-gateway.md)
shows the path of a call in diagrams.

Claude Code reaches it through the [broker](../broker/README.md), which holds the
token and key that Claude Code cannot.
[From Claude Code to a tool server](../../docs/concepts/claude-code-to-tool-server.md)
shows that whole path.

## Run it

Complete steps 1 to 5 of the [quickstart](../../docs/quickstart.md) first, so
Keycloak, the mock model, the authorization server and the model gateway are running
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

### Options

| Option | Effect |
|---|---|
| `--as-ca PATH` | Required. The certificate authority to trust for the authorization server, whose signing keys the gateway fetches |
| `--tls-cert PATH`, `--tls-key PATH` | Required. The gateway's own certificate and its key |
| `--dpop-nonce-key PATH` | Required. The secret file nonces are made from |
| `--dpop-replay-dir PATH` | Required. The private folder for the record of used proofs ([the replay stores](../../docs/concepts/replay-stores.md)) |
| `--tool-policy FILE` | Required. Which tools each tool server owns and which each user may use, read once at start |
| `--github-token-dir PATH` | A folder with one GitHub token file for each user, named for the user. Needed only when the policy gives a user one of GitHub's tools |
| `--addresses FILE` | Use the lab addresses in `FILE` in place of the usual ones ([the lab on other addresses](../../docs/other-addresses.md)) |
| `MCP_GATEWAY_UPSTREAM_TOKEN` (environment) | Required. The shared secret the mock tool server expects |

The gateway has no Bearer mode. If the tool policy, the GitHub token folder, the
authorization server's certificate authority or the shared secret is missing or
wrong, it prints one line and does not start.

## Add GitHub's tool server

This part is optional, and the only part of the lab that uses something real: your
GitHub account. It puts GitHub's own MCP server, at its read-only address
`https://api.githubcopilot.com/mcp/readonly`, behind the gateway beside the mock.
Claude Code then sees the tools of both in one list.
[Two tool servers behind one gateway](../../docs/concepts/two-tool-servers.md) has
the pictures.

Read this first:

- **The gateway connects to the internet.** What a model writes into a tool call
  goes to GitHub, and text that anyone on GitHub wrote comes back to the model.
  Use synthetic prompts only.
- **The gateway holds two real secrets**, one GitHub token for each lab user. They
  never reach the broker or Claude Code. GitHub sees your account, not the lab's
  users.
- **How narrow the tokens are is up to you.** The gateway cannot see what a token
  may do. It refuses a classic token (`ghp_`), which cannot be limited to public
  repositories, and that is all it can check. Make the tokens exactly as below.

**1. Make two tokens.** On GitHub, open Settings, Developer settings, Personal
access tokens, Fine-grained tokens, and choose Generate new token. For each:

| Field | Value |
|---|---|
| Token name | `lab-synthetic-employee` for the first, `lab-synthetic-analyst` for the second |
| Expiration | 7 days or less |
| Repository access | Public repositories |
| Permissions | none added |

**2. Put each token in its own file.** Copy the first token on GitHub's page, then
run this in a terminal with the paths loaded. It writes the clipboard to a file
only you can read and empties the clipboard. The token is never typed or shown.

```sh
(
  set -eu
  umask 077
  mkdir -p -m 700 "$mcp_work/github-tokens"
  pbpaste > "$mcp_work/github-tokens/synthetic-gateway-subject-01"
  pbcopy < /dev/null
)
```

Copy the second token, then:

```sh
(
  set -eu
  umask 077
  pbpaste > "$mcp_work/github-tokens/synthetic-gateway-subject-02"
  pbcopy < /dev/null
)
```

The file names are the two users' mapped identities. `synthetic-employee` is the
first and `synthetic-analyst` the second.

**3. Write a tool policy that names both servers.** GitHub's server offers 29
tools. This policy names three, gives `synthetic-employee` one of them and
`synthetic-analyst` all three; the other 26 are never shown.

```sh
(
  set -eu
  umask 077
  printf '{"servers": {"mock": ["lab_echo", "lab_add"], "github": ["get_file_contents", "search_repositories", "list_commits"]}, "tools": {"synthetic-gateway-subject-01": ["lab_echo", "get_file_contents"], "synthetic-gateway-subject-02": ["lab_echo", "lab_add", "get_file_contents", "search_repositories", "list_commits"]}}' \
    > "$mcp_work/tool-policy-github.json"
)
```

**4. Start the MCP gateway with both.** Press Ctrl-C in the MCP gateway's terminal
and start it with the new policy and the folder of tokens. The mock tool server
keeps running.

```sh
cd "$repo/components/gateway"
MCP_GATEWAY_UPSTREAM_TOKEN="$(cat "$mcp_work/upstream.token")" \
  uv run python mcp_gateway.py \
  --as-ca "$as_work/tls/ca.pem" \
  --tls-cert "$mcp_work/tls/server.pem" \
  --tls-key "$mcp_work/tls/server.key" \
  --dpop-nonce-key "$mcp_work/dpop/nonce.key" \
  --dpop-replay-dir "$mcp_work/dpop" \
  --tool-policy "$mcp_work/tool-policy-github.json" \
  --github-token-dir "$mcp_work/github-tokens"
```

If it stops at once with `GitHub token configuration invalid`, a token file is
missing, can be read by others, holds a classic token, or both files hold the same
token.

**5. Run Claude Code through the broker**, with the same command as
[above](#run-it). Signed in as `synthetic-employee`, it ends with:

```text
MCP tools: mcp__lab__get_file_contents, mcp__lab__lab_echo
MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}
MOCK_TOOL_OK — get_file_contents returned: [Resource from lab at repo://octocat/Hello-World/…/contents/README] Hello World!
```

The mock model is scripted to ask for `lab_echo` and then for `get_file_contents`,
to read the file `README` of the public repository `octocat/Hello-World`. The
third line is what GitHub returned, as Claude Code hands it to the model: the
file's text, `Hello World!`, and after it a line of JSON with the same result. The MCP gateway's terminal shows
`tool_called` twice for the user, once naming each tool.

Signed in as `synthetic-analyst`, the first line lists five tools:
[sign out first](../../docs/concepts/two-users.md#being-the-second-user-on-one-mac).
On GitHub's page of fine-grained tokens, each token now shows when it was last
used. That is how to see from outside that each user's requests carried that
user's token.

**When GitHub does not answer, or refuses a token**, the user keeps the mock's
tools. The first line is then `MCP tools: mcp__lab__lab_echo`, and the gateway's
terminal has a line with `event=tool_server_failed`, `server=github` and a reason.
The other user is not affected by one user's refused token.

**6. Afterwards, revoke both tokens** on GitHub's page (Delete), and remove the
files:

```sh
rm -rf "$mcp_work/github-tokens" "$mcp_work/tool-policy-github.json"
```

Start the MCP gateway again with the command under [Run it](#run-it) to go back to
the mock alone.

## Test it

```sh
uv run python -m pytest -q tests/test_mcp_gateway.py tests/test_mcp_gateway_properties.py tests/test_mcp_two_servers.py
```

Expect 275 passed. All tests run offline, against the SDK-built
[mock tool server](../mock-mcp/README.md) in the same process, against a stand-in
for GitHub's server, and against hand-made stand-ins for malformed replies. No
test connects to the internet or needs a GitHub token.

### The real Claude Code CLI, offline

With the lab services stopped, this runs the installed Claude Code through the
broker's MCP mode, both gateways, the mock model, the mock tool server and a
stand-in for GitHub's tool server, all in one process. It needs no Keycloak, no
browser, no certificates, no internet and no GitHub token, and takes a few
seconds. Run it after a Claude Code update to see whether anything the lab relies
on has changed:

```sh
uv run python manual_claude_check.py --mcp
```

It ends with `MCP tools: mcp__lab__get_file_contents, mcp__lab__lab_echo`, the
model's reply carrying each tool's result (`MOCK_TOOL_OK — lab_echo returned: …`
and `MOCK_TOOL_OK — get_file_contents returned: …`, the second a reply recorded
from GitHub's real server), and
`Offline Claude Code MCP check passed`. The MCP gateway's two `tool_called` lines
are among the log lines before them.

## How it works

- [`mcp_gateway.py`](mcp_gateway.py). The request handler, `mcp`, runs the checks
  in a fixed order and forwards nothing until all pass: no `Origin` header; one
  DPoP credential; a valid MCP token; a valid proof with a current nonce; the lab
  client and the `mcp:invoke` scope; headers that agree with the body
  (`read_request`); the proof recorded against replay; then the per-tool rule.
- The token, proof and replay checks are imported from [`gateway.py`](gateway.py)
  and the authorization server's folder. They are the same code the model gateway
  runs, given a different audience and scope.
- `upstream_request` builds a tool server's request from named fields only (for
  GitHub's server it also writes two arguments as headers, see [Limits](#limits)), and
  `complete_result` accepts back only a complete result. A reply may be one JSON
  object or an event stream that holds exactly one event; `one_event` reads the
  second and refuses every other stream.
- The two tool servers, `mock` and `github`, and their addresses are written in
  the code. `forward` sends a call to the server that owns the tool. For a list it
  asks, at the same time, each server that owns one of the caller's tools, keeps
  from each only that server's own tools, and leaves out a server that fails.
- A server's credential is chosen in one place, `credential` in `create_app`: the
  mock's shared secret, or the GitHub token of the user who asks.
  `load_github_tokens` reads those tokens at startup, one file per user.
- The tool policy is a JSON file with two fields, read once at startup by
  `load_tool_policy`: `servers` names the tools each tool server owns, and `tools`
  names each user's tools by their mapped identity. A tool with two owners, or a
  user's tool with none, stops the gateway at start.
- [The MCP gateway, step by step](../../docs/concepts/mcp-gateway.md), with
  diagrams, and
  [the design decision](../../workflow/decisions/0003-mcp-through-the-broker-with-its-own-tokens.md).

## Limits

**What it serves**

- Tools only, from the mock tool server and, if added, GitHub's. A third server
  needs a change to the code. Prompts, resources, subscriptions, tasks and
  requests for user input are refused.
- DPoP only. It will not start without a nonce key and a replay folder.
- An ordinary MCP client cannot use it directly; Claude Code reaches it through
  the broker. It requires a DPoP-bound token and proof, where the MCP
  specification's own model is a bearer token, and the lab's authorization
  server has no sign-in page for such a client. The metadata is published
  because the specification requires it.
- The policy is read once at startup, and it has no rules about a tool's
  arguments. A user the policy does not name is a valid caller with no tools.
- A tool the policy names but the tool server does not have is forwarded. The
  caller sees the tool server's own error when it comes as a result marked as
  an error, as the mock's does, and a 502 when it comes as a protocol error.

**What a tool server may send**

- A reply is one JSON object, or a stream that holds exactly one event with one
  complete result. That is the form GitHub's server answered a list request and
  a tool call in on 2026-12-18. If a server starts to send progress messages or
  more than one event, its tools stop working here, and the other server's go
  on.
- A tool result's structured part may be an object or a list. GitHub's
  `list_commits` sends a list.
- Tool descriptions, argument schemas and tool results are relayed as received.
  The gateway checks their shape, not their wording, so a tool server's text,
  including its error messages, reaches the caller and the model. Only tool
  servers you trust belong behind it.

**Tool lists**

- A tool server may send its list in pages. The gateway fetches every page for
  every `tools/list` and replies with one list, so the reply does not show how
  many tools were hidden. It keeps no copy, so a longer list takes longer, and
  a caller who measures time can guess that a tool server has many tools,
  though not which or how many. GitHub's server sends all 29 of its tools,
  about 147,000 characters, every time.
- A tool server whose list has more than 20 pages, or more than 1 MB in all, is
  left out as a failed server; with the mock alone, the request is then
  refused. The joined list has the same 1 MB limit, and the mock's tools are
  counted first; a server whose tools no longer fit is left out of that list.
- A `tools/list` request that carries a page marker (`cursor`) is refused,
  because the gateway never hands one out.

**With GitHub's tool server**

- The gateway connects to the internet and holds real GitHub tokens. It cannot
  see what a token may do: a token that reaches private repositories would work
  as well. It sends GitHub what the model wrote into a tool call, and relays
  what GitHub returns.
- Both GitHub tokens belong to one GitHub account, so GitHub sees one account,
  whichever lab user asks.
- GitHub's tools want the arguments `owner` and `repo` repeated as request
  headers (`Mcp-Param-owner`, `Mcp-Param-repo`), a rule a tool states in its
  list. The gateway passes on no `Mcp-Param` header from its caller and writes
  these two itself. It does not read the rule from the list: the two names are
  in its code (`REPEATED`), and a test compares them with a recorded list. A
  tool that asks for any other argument as a header is refused by its server,
  and the caller gets a 502. Only plain names were ever sent to GitHub's real
  server: a name with other characters goes in the protocol's Base64 form,
  which GitHub's server has not been seen to read.
- The certificate of GitHub's server is checked against the list of authorities
  that comes with the HTTP library, not the Mac's own list.

**Records and secrets**

- The audit log is the only record of who called which tool, since the mock
  sees only the gateway's shared secret, and GitHub sees only a token the owner
  made. It records the user's mapped identity and the name of an allowed tool,
  never arguments or results.
- A server left out of a list is named in the log only when the list was still
  answered. When no server answers, the log has the first failure only.
- The mock tool server is reached over plain HTTP on loopback with a shared
  secret, the same for every user.
