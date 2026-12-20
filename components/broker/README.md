# Credential broker

## What it is

A local process that stands between Claude Code and the gateway. It signs the user
in, exchanges the ID token for a gateway token bound to a DPoP key, and launches
Claude Code pointed at a temporary loopback listener. Claude Code holds only a
random secret for that one session; the broker holds the gateway token and signs a
fresh proof for every request. This directory covers Component 6 (the broker) and
Component 7 (keeping the DPoP key in hardware: Apple's Secure Enclave on a Mac, the
Trusted Platform Module on a Windows laptop). The broker runs on macOS and on
[Windows 11](#on-windows).

## Run it

The [quickstart](../../docs/quickstart.md) runs the broker as its last step. The
command below assumes its lab paths are loaded and that Keycloak, the authorization
server, the gateway (all with DPoP) and the mock are running.

```sh
uv run python broker.py "$as_work/exchanger" \
  --keycloak-ca "$LAB_TLS_DIR/ca.pem" \
  --as-ca "$as_work/tls/ca.pem" \
  --gateway-ca "$gateway_work/tls/ca.pem"
```

Sign in with the synthetic user when the browser opens. Expect `MOCK_OK`, a broker
`invocation_succeeded` event, and a matching event in the gateway's log. A nonce
challenge produces two gateway request IDs under one broker request ID. The broker
exits when the CLI exits and closes its listener.

The first argument is the directory holding the exchange client's private key. The
broker refuses a directory inside the repository or one that other users can read.

### With MCP tools

With `--mcp-gateway-ca` the broker also becomes Claude Code's MCP server. It
exchanges the one sign-in for a second, MCP token, and relays Claude Code's MCP
requests to the [MCP gateway](../gateway/README-mcp.md), whose README has the setup
and the command. Claude Code then lists the tools the signed-in user is allowed,
and the broker prints them before the model's reply. The mock model asks for
`lab_echo`, Claude Code calls it through the broker, and the reply carries what
the tool returned:

```text
MCP tools: mcp__lab__lab_echo
MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}
```

If a tool call fails or is refused, the broker says so and exits with code 1, even
though Claude Code reports its turn as a success:

```text
A tool call failed or was refused
```

The broker knows because every tool call passes through it. It notes whether each
one came back as a result without an error; it reads nothing else from the answer.
A call the broker itself refuses, or one that ends in any other way, counts as
failed. Exit code 0 therefore means Claude Code finished and every tool call the
broker saw came back as a result without an error. One gap: a call still waiting
for its answer when Claude Code exits is not counted.

Claude Code is started with one permission rule, `--allowedTools mcp__lab`: it may
call the tools of the broker's own MCP server without asking, since nobody is there
to ask. Which tools that server has for this user is decided by the MCP gateway.

[From Claude Code to a tool server](../../docs/concepts/claude-code-to-tool-server.md)
shows the whole path in diagrams.

### With a person typing

With `--interactive` the broker gives Claude Code no prompt. It starts Claude
Code on the terminal the broker was started in, and you type. Add the option to
any of the commands above; with `--mcp-gateway-ca` the session has the lab's
tools as well. The broker's log goes to standard error, so send it to a file to
read it while the session runs:

```sh
uv run python broker.py "$as_work/exchanger" \
  --keycloak-ca "$LAB_TLS_DIR/ca.pem" \
  --as-ca "$as_work/tls/ca.pem" \
  --gateway-ca "$gateway_work/tls/ca.pem" \
  --interactive 2> "$as_work/broker.log"
```

After the sign-in the broker prints the latest time the session can end, one hour
after the sign-in, and Claude Code's prompt appears. A token lasts five minutes
at most, so the broker gets the next ones when two minutes are left: it asks
Keycloak for a fresh ID token with a refresh token it keeps in memory, and
exchanges that as it did the first
([diagram](../../docs/concepts/interactive-session.md#how-a-session-is-kept-alive)).
You do not sign in again and nothing shows on the screen.

The session ends when you leave Claude Code (Ctrl-C twice), or with one of these
lines, after which the broker stops Claude Code, puts the terminal back and exits
with code 0:

| The line says | What happened |
|---|---|
| its sign-in has lasted one hour | The limit. Start the broker again for a new session |
| it could not be renewed, because the request was refused | Keycloak or the authorization server said no, for example because the person was disabled or the sign-in ended at Keycloak. The session ran on until the tokens it had expired, five minutes at most |
| it could not be renewed, because a service could not be reached | Keycloak or the authorization server gave no answer. The broker tried every 15 seconds until the tokens expired |
| its token has expired | The computer slept past the tokens' end |

If the signing helper stops, as it does when the screen locks, or answers wrongly,
the session ends at once too. That is a failure and not an ending: the broker prints
a line that begins `The broker stopped: the signing helper stopped, or gave an
answer the broker cannot use.`, the log says `session_failed` and the exit code is 1. The same holds for a
fixed prompt.

The log has an event for each renewal (`session_renewed`), for each try that
failed (`session_renewal_unavailable`, `session_renewal_refused`,
`session_renewal_signer_failed`) and for the end (`session_ended`).

The longest session run so far lasted 53 minutes and was renewed 17 times, with
Claude Haiku 4.5 on Amazon Bedrock and the Secure Enclave key, on 2026-12-19
([record](../../workflow/releases/0.18.0/real-model-long-session/outcome.md)).
No session has been run to its one hour.

A Keycloak started from an older copy of the lab issues no refresh token. The
broker then stops before starting Claude Code and says so: run
`docker compose down` in `components/oauth-lab`, start Keycloak again, and start
the broker again. If the broker returns to the shell at once instead, look at
the log file's line `The broker stopped: …`, which says why in
[fixed words](../../docs/broker-failure-points.md#what-the-broker-says-when-it-stops).

What is different from a fixed prompt, and why:

- With `--mcp-gateway-ca`, the broker prints no tool list and does not report a
  failed or refused tool call itself: Claude Code shows it, and the exit code is
  Claude Code's own.
- Claude Code asks three questions on its first run: a theme, its security
  notes, and whether it may trust the folder. The broker answers them beforehand
  in the throwaway configuration folder it makes for the session
  (`seed_config`). Your own Claude Code settings are not read or changed.
- Claude Code is started with `--permission-mode default`. In its "auto" mode it
  adds your local folder paths to every request, and the Bedrock adapter refuses
  such a request. If you switch to auto mode during the session, requests are
  refused until you switch back.
- Claude Code shares the broker's terminal session, so it hears when the window
  changes size. The broker saves the terminal's settings and restores them when
  the session ends, however it ends.
- If the log would go to the terminal, the broker holds its log lines until
  Claude Code has left the screen and writes them then; a broker killed
  outright, or a closed window, loses the lines it was holding. Sent to a file
  as above, they are written as they happen. Claude Code's own error output
  goes to the screen, never to that file.
- Claude Code is stopped as one process, not as a group. If `--claude` names a
  wrapper script, the script must end with `exec`, or the program behind it
  outlives the session.
- Claude Code keeps its own record of the conversation in the configuration
  folder; it can only be told not to for a fixed prompt. The folder is readable
  by your account only and the broker deletes it at the end. If the broker is
  killed with no chance to clean up, the folder stays in the temporary
  directory, named `llm-broker-` and some letters, until you delete it.

[An interactive session](../../docs/concepts/interactive-session.md) shows the
parts and the three ways a session ends.

### With the hardware signer

Build the helper and add `--secure-signer` as described in the
[signer README](native/README.md). The DPoP key is then created for the session
inside the Mac's Secure Enclave, or a Windows laptop's Trusted Platform Module
(TPM), and cannot be exported. The option also works together
with `--mcp-gateway-ca`: the model token and the MCP token are then both bound to
the hardware key, and the helper signs the proofs for both gateways.

### On Windows

The broker runs on Windows 11 from PowerShell, in all three ways above: a fixed
prompt, with MCP tools, and with a person typing. With `--secure-signer` the DPoP
key is kept in the laptop's TPM
([how](../../deploy/aws/README-windows.md#the-key-in-the-tpm)); without it, it is
the software key. The servers are not run on Windows, so the
laptop joins [an AWS host](../../deploy/aws/README-windows.md).
[The laptop side on Windows](../../docs/concepts/windows-laptop.md) says what
differs. To try the broker and the installed Claude Code alone, with no lab at
all, on a Mac or on Windows:

```sh
uv run python manual_broker_check.py --mcp
```

It puts the mock model and the mock tool server in the broker's own process in
place of the two gateways. With no option it runs the text-only prompt, and with
`--interactive` you type.

### Options

| Option | Effect |
|---|---|
| `CLIENT_DIR` (first, no option name) | Required. The folder with the exchange client's key, which the quickstart makes |
| `--keycloak-ca PATH` | Required. The certificate authority to trust for Keycloak |
| `--as-ca PATH` | Required. The certificate authority to trust for the authorization server |
| `--gateway-ca PATH` | Required. The certificate authority to trust for the model gateway |
| `--model NAME` | Model name passed to the CLI. Default `sonnet` |
| `--claude PATH` | The Claude Code executable. Default `claude` on `PATH` |
| `--secure-signer PATH` | Use the signing helper at `PATH` for the DPoP key: the Secure Enclave helper on a Mac, the TPM helper on Windows |
| `--text-only` | The restricted profile required by the Bedrock backend: at most 10,000 output tokens, no thinking, no retries, no prompt caching. Despite its name it can be combined with MCP mode, for a Bedrock route that carries tool calls |
| `--interactive` | Start Claude Code on this terminal with no prompt, for a person to type, for up to an hour. Needs a terminal. Combines with every option above and below |
| `--addresses FILE` | Use the lab addresses in `FILE` in place of the usual ones ([the lab on other addresses](../../docs/other-addresses.md)) |
| `--mcp-gateway-ca PATH` | MCP mode: also relay Claude Code's MCP requests to the MCP gateway, trusting this certificate authority. The broker's prompt then asks for something a tool can do, naming no tool |

## Test it

```sh
uv run python -m pytest -q
```

Expect 429 passed and 66 skipped on a Mac. Of the 66, 49 are hardware tests that run
only when `SECURE_SIGNER_TEST_BINARY` points at the built helper, 41 of them on a Mac
with a Secure Enclave; the [signer README](native/README.md) gives the command. The
rest are for Windows. How the broker
treats a helper that answers badly is tested everywhere, with a stand-in helper
(`tests/test_hardware_signer_stand_in.py`).

## How it works

- [`broker.py`](broker.py) — key and token acquisition, the local listener and its
  boundary checks, the clean child environment, and supervision of the CLI. In MCP
  mode, also the `/mcp` path (`forward_mcp`) and the configuration file Claude Code
  is given (`write_mcp_config`).
- [`broker_reasons.py`](broker_reasons.py) — the fixed words the broker prints
  when it stops, and which stage of its work each belongs to.
- [`broker_windows.py`](broker_windows.py) — what Windows does its own way: the
  job that ends Claude Code, requests to stop, and the console.
- [`hardware_signer.py`](hardware_signer.py) — the pipe protocol to the signing
  helper, with size limits and a timeout.
- [`native/SecureSigner.swift`](native/SecureSigner.swift) — the helper on a Mac:
  it creates the key, refuses to sign for any address but the lab's four
  (Keycloak's token address, the authorization server and the two gateways), and
  exits when the screen locks.
- [`native/TpmSigner.cs`](native/TpmSigner.cs) — the helper on Windows, with the
  key in the TPM; it speaks the same lines and signs for the same four addresses.
- [`native/build_signer.py`](native/build_signer.py) — builds either helper, for
  the lab's own addresses or those of an `--addresses` file.
- [One request, end to end](../../docs/concepts/request-walkthrough.md) shows where
  the broker sits in the whole flow.
- Design specs: [Component 6](../../docs/component-06/design-spec.md),
  [Component 7](../../docs/component-07/design-spec.md).

The child gets a minimal environment and a temporary configuration directory, with
built-in tools, hooks and slash commands disabled. Before forwarding, the broker moves
one inline system message from the CLI into the request's top-level `system` field,
at any point in the conversation; a second one, or one that is not text, is refused.
So is a body with such a message and a number too large for a float, such as
`1e999`: the broker cannot write that number back as JSON.

## What it costs in time

Measured on 2026-12-15 on one Mac (Apple M3 Max) with the mock model and every process
on that machine. Medians, in milliseconds:

| | Software key | Secure Enclave key |
|---|---|---|
| A request to the gateway without the broker | 4.1 | 3.2 |
| The same request through the broker | 5.1 | 10.8 |
| Of that, making the proof | 0.2 | 6.8 |
| A request of 100 KB without the broker | 4.6 | 3.7 |
| The same 100 KB through the broker | 7.4 | 11.9 |
| When the gateway asks for a new nonce, so the broker sends twice | 7.0 | 19.6 |
| After 7 quiet seconds, when the connection has closed | 27.8 | 40.9 |
| After 62 quiet seconds, when the nonce is too old as well | 38.7 | 59.4 |
| While the session's tokens are being renewed | 5.2 | 12.0 |

So the broker adds about 1 millisecond to a small request with the software key, about 3
to one of 100 KB, and about 8 to either with the Secure Enclave key. A Windows laptop's TPM takes about 35 for one signature; the rest was not
measured there.

The larger cost is waiting. The broker handles one request at a time, model and MCP
together, and holds its turn until the reply is complete. A tool list asked for during a
streamed reply of 315 milliseconds took 300 in place of about 10. That rule is not
needed to keep proofs, nonces and renewed tokens in order. It makes one person's model
requests take turns in place of meeting at the Bedrock adapter, which serves one at a
time and refuses a second.
[Two requests at once](../../docs/concepts/request-walkthrough.md#two-requests-at-once)
shows it, and [the record](../../workflow/releases/0.17.0/broker-timing/outcome.md) has
every figure, how it was measured and what was not.

## Limits

- A smoke harness, not a daily tool: a fixed prompt, one for each mode, or with
  `--interactive` a person typing; built-in tools disabled either way. A fixed
  prompt ends when the first five-minute token expires; an interactive session
  is renewed for one hour at most.
- With the Bedrock backend, a reply that sends nothing for 15 seconds is ended:
  the broker waits that long for the gateway, and the gateway for Bedrock. Seen
  live before the first piece of a reply, where Claude Code showed "API Error:
  504"; between two pieces the reply ends with an error event instead
  ([detail](../../docs/limitations.md)).
- An interactive broker holds a Keycloak refresh token in memory, tied to the
  session's key. A person disabled at Keycloak keeps a running session until
  the tokens it has expire, five minutes at most.
- In an interactive session Claude Code shows two warnings at its start, that
  prompt caching is off and that it does not recognise the model's name, and at
  its end a line beginning "Resume this session with". The session that line
  names is in the folder the broker deletes, so it cannot be resumed. A later
  Claude Code version may ask a new first-run question; answer it by hand.
- During an interactive session the conversation is on disk, in the broker's
  temporary folder, until the broker exits.
- "Built-in tools disabled" is about the model. At Claude Code's prompt the
  person can still start a line with `!` to run a shell command on this Mac,
  or write `@` and a path to attach a file, and what comes of it is sent to
  the model with the next message. Claude Code documents no way to turn
  either off. Do not attach or print anything you would not send to the model.
- A long reply is cut by whichever limit it meets first: the route's output
  tokens, 1 MB as the gateway writes it, or 60 seconds for one request, which
  the gateway and the broker each count.
- In MCP mode with the mock model, Claude Code calls a tool only because the mock
  is scripted to ask for `lab_echo`, and then for GitHub's `get_file_contents`
  when that tool is offered. With the Bedrock backend on a route with tool
  use, the model chooses; that was run live on 2026-12-07
  ([record](../../workflow/releases/0.9.0/real-model-tool-call/outcome.md)) and
  2026-12-08 with Claude Haiku 4.5, and on 2026-12-19 with Claude Sonnet 4.6 as
  well. Any tool the MCP gateway
  shows the user may be called without a prompt. The
  broker relays MCP requests without reading them; the MCP gateway does the
  checking. Of Claude Code's headers it passes on only `MCP-Protocol-Version`,
  `Mcp-Method` and `Mcp-Name`, so a tool that needs an `Mcp-Param` header from
  Claude Code is not supported. GitHub's tools need two, and the MCP gateway
  writes those itself.
- The broker handles one request at a time, model and MCP together, and a request's wait
  for its turn counts against its own limit: 35 seconds for an MCP request, 60 for a
  model request. One that waits too long gets 504
  ([what it costs](#what-it-costs-in-time)). In two typed sessions with real
  models on 2026-12-19, 4 of 79 requests waited, 1.5 seconds at most. Two were
  MCP requests, which waited 75 and 127 milliseconds for the end of the reply
  that had asked for the tool
  ([record](../../workflow/releases/0.18.0/real-model-long-session/outcome.md)).
- With the Bedrock backend, a request sent just after another was interrupted can fail
  with 502. The broker's turn is free as soon as the caller leaves, but the gateway's
  Bedrock adapter stays busy until Bedrock answers the request that was given up.
  A person typing did not meet it in those two sessions: after 9 requests the
  caller left, the next came 2.4 seconds later or more, and none failed.
- The signing helper may take up to five seconds to make a proof. The broker
  waits on a separate thread and goes on with its other work: other requests are
  read, the session's tokens are renewed, and a caller who leaves a model request
  is noticed. A request whose proof arrives after the session has ended is not
  sent. One whose proof arrives after the tokens were renewed is sent with the
  older token it started with; that token is normally valid for two more
  minutes, and if it is not the gateway refuses it. When the broker ends it
  closes the helper first, so it does not wait for a proof nobody wants.
- A proof being made for a caller who has left is not stopped: the helper makes
  one proof at a time, so the next request's proof waits behind it. With a
  helper that answers slowly and several callers leaving in a row, that wait can
  add up to more than five seconds.
- A request whose caller leaves is not sent to its gateway, model or MCP, and
  the wait for an answer already asked for is given up. A tool call that had
  reached the tool server by then may still have run: the broker cannot know.
  Two cases escape this. The web server stops watching a connection that sends
  anything after a request's body, so a caller who does that and then leaves is
  not noticed and its request is sent; Claude Code does not. And a caller who
  leaves in the instant its proof arrives is noticed just after the request
  went out, not before.
- In MCP mode with a fixed prompt, the broker reads Claude Code's machine-readable session report to
  print the tool list. That format is not a contract and may change with a Claude
  Code update; `manual_claude_check.py --mcp` in the gateway folder checks it in
  seconds, and a job runs it every day with the newest Claude Code
  ([what it covers](../gateway/README.md#the-real-claude-code-cli-offline)).
- Code running as the same macOS user can read the child's session secret or drive
  the broker. Hardware custody stops the key being copied; it does not decide who
  may use it.
- The software DPoP key can be extracted by a debugger with Developer Tools
  authorization ([evidence](../../docs/component-06/debugger-extraction-verification.md)).
- The signing helper is an unsigned local build and detects screen lock by polling.
