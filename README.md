# Secure Claude Code – MCP & LLM Gateway

If someone copies an AI assistant's pass to a service, can they use it too?
This lab shows how to make a stolen pass useless on its own.
For each request, the service also asks for a fresh digital signature.

> **This is a learning lab, not a product.** Use only synthetic identities,
> made-up data and disposable keys. Never use patient data, production tokens
> or enterprise secrets. Read [Known limitations](#known-limitations) first.
> One optional part uses something real: two GitHub tokens that read public
> repositories only, for [GitHub's tool server](components/gateway/README-mcp.md#add-githubs-tool-server).

Claude Code runs on macOS, or on Windows 11 when it joins an AWS host that a
Mac has set up.
A program on the laptop, the [broker](docs/glossary.md#credential-broker),
keeps the pass (an [access token](docs/glossary.md#access-token)) and gets
a signed proof for each request. A [model gateway](docs/glossary.md#model-gateway) checks both
before forwarding the request to a large language model (LLM).

Claude Code can also ask for [tools](docs/glossary.md#tool) through the
[Model Context Protocol (MCP)](docs/glossary.md#mcp-model-context-protocol).
A separate [MCP gateway](components/gateway/README-mcp.md) checks which tools
you can see and use. For example, both lab users can echo text with `lab_echo`.
Only `synthetic-analyst` can add numbers with `lab_add`. The same gateway can
also stand in front of GitHub's own tool server, with a GitHub token for each user
that never reaches the laptop.

## The idea in three minutes

Follow a thief who copies a token. The video shows what stops the thief,
where the protection ends and which standards the story illustrates.

[![A night street with a house, a thief's room and a guarded gate, under the title Secure Claude Code – MCP & LLM Gateway. Select to get the video.](docs/media/secure-claude-code-explainer-poster.jpg)](docs/media/secure-claude-code-explainer.mp4)

Select the picture, then **View raw** to download the video
(3 minutes 22 seconds, about 8 MB, with captions and narration).
The [documentation index](docs/README.md) lists six more videos.

[Sixteen slides](docs/media/secure-claude-code-deck.pdf) show a real run on
2026-12-08 with Amazon Bedrock, the model service from Amazon Web Services
(AWS). The slides show sign-in, two users with different tools, the gateway
rejecting a stolen token and the limits of the lab.

## What it demonstrates

The lab uses OAuth 2.0 to grant access. The links explain each term.
The numbered RFCs are the standards behind the steps.

| Standard | Where it is used |
|---|---|
| [OpenID Connect](docs/glossary.md#openid-connect-oidc) with [PKCE](docs/glossary.md#pkce-proof-key-for-code-exchange) ([RFC 7636](https://www.rfc-editor.org/rfc/rfc7636.html), [RFC 8252](https://www.rfc-editor.org/rfc/rfc8252.html)) | You sign in through your browser with [Keycloak](docs/glossary.md#keycloak) |
| [Token exchange](docs/glossary.md#token-exchange) ([RFC 8693](https://www.rfc-editor.org/rfc/rfc8693.html)) | The broker trades a signed [ID token](docs/glossary.md#id-token) from Keycloak for access to one gateway |
| [`private_key_jwt` client authentication](docs/glossary.md#client-assertion-private_key_jwt) ([RFC 7523](https://www.rfc-editor.org/rfc/rfc7523.html), as updated by [RFC 10070](https://www.rfc-editor.org/rfc/rfc10070.html)) | The broker signs a short statement to identify itself to the [authorization server](docs/glossary.md#authorization-server-as) |
| [JWT](docs/glossary.md#jwt-json-web-token) [access tokens](docs/glossary.md#access-token) ([RFC 9068](https://www.rfc-editor.org/rfc/rfc9068.html)) | The server checks your permissions and signs a token for the chosen gateway |
| [DPoP](docs/glossary.md#dpop-demonstrating-proof-of-possession) with server [nonces](docs/glossary.md#nonce) ([RFC 9449](https://www.rfc-editor.org/rfc/rfc9449.html)) | The broker proves it holds the same key at sign-in, at token exchange and on each gateway request |
| Apple [Secure Enclave](docs/glossary.md#secure-enclave), or a Windows laptop's [TPM](docs/glossary.md#trusted-platform-module-tpm) | Optional hardware signs without revealing the private key |
| Amazon [Bedrock Converse](docs/glossary.md#bedrock-converse) API | The model gateway uses temporary AWS credentials from its [instance role](docs/glossary.md#instance-role) |

## Architecture

[The whole lab in one picture](docs/concepts/the-whole-lab.md) adds the browser,
GitHub's tool server and the boundaries between the laptop, the server side and
the outside, with one table of who holds what.

This example uses MCP and hardware signing. The numbers are default ports,
the places where services listen. Blue arrows follow a model request, orange
arrows follow a tool call and dotted arrows show sign-in and trust checks.
The gateways check [scope](docs/glossary.md#scope) (what the token allows)
and block [replay](docs/glossary.md#replay-protection) (using a proof twice).

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 280}}}%%
flowchart TD
    KC["Keycloak · 8080<br/><i>holds: the user's sign-in</i>"]
    AS["Authorization server · 8081<br/>issues the two tokens<br/><i>holds: its signing key, the list<br/>of who may have which token</i>"]
    CC["Claude Code<br/><i>holds: a one-session<br/>secret, nothing else</i>"]
    B["Credential broker<br/><i>holds: model token, MCP token,<br/>its own client key</i>"]
    SE["Secure Enclave or TPM signer<br/><i>holds: DPoP private key,<br/>cannot be exported</i>"]
    LG["Model gateway · 8082<br/><i>holds: AWS credentials for Bedrock</i><br/>checks token, scope, proof,<br/>nonce and replay"]
    MG["MCP gateway · 8083<br/><i>holds: tool rules,<br/>tool server credentials</i><br/>same checks, then per-tool rules"]
    M["Mock model · 8765"]
    BR["Amazon Bedrock"]
    T["Mock tool server · 8767"]
    CC ==>|"model request,<br/>session secret"| B
    CC ==>|"tool call,<br/>session secret"| B
    B ==>|"model token<br/>+ fresh proof"| LG
    B ==>|"MCP token<br/>+ fresh proof"| MG
    LG ==>|"mock<br/>backend"| M
    LG ==>|"Bedrock backend, using<br/>the AWS credentials"| BR
    MG ==>|"its own<br/>credential"| T
    B -->|"asks for<br/>each proof"| SE
    KC -.->|"proof of the user's<br/>browser sign-in"| B
    AS <-.->|"up: ID token, signed client<br/>statement and proof<br/>back: one token per exchange"| B
    AS -.->|"its public keys"| LG
    AS -.->|"its public keys"| MG
    linkStyle 0,2,4,5 stroke:#2563eb,stroke-width:3px
    linkStyle 1,3,6 stroke:#d97706,stroke-width:3px
    classDef laptop fill:#1e3a5f,stroke:#60a5fa,color:#fff
    classDef ident fill:#3b2f5f,stroke:#a78bfa,color:#fff
    classDef host fill:#14532d,stroke:#4ade80,color:#fff
    classDef back fill:#3f3f46,stroke:#a1a1aa,color:#fff
    class CC,B,SE laptop
    class KC,AS ident
    class LG,MG host
    class M,BR,T back
```

1. **On the laptop (blue)** the broker opens your browser to sign in.
   It launches Claude Code with a random secret for this session only.
   Claude Code gets no gateway token, signing key or AWS credentials.
2. **The identity services (purple)** check who you are and what you can do.
   The authorization server verifies Keycloak's signature. It accepts an ID
   token up to one minute old, once for model access and once for tool access, if allowed.
3. **The broker** keeps the model token. It gets a separate tool token only
   with `--mcp-gateway-ca PATH`. Each lasts **at most five minutes**.
   With `--interactive`, the broker starts [renewing tokens](docs/concepts/interactive-session.md#how-a-session-is-kept-alive)
   when two minutes remain. You can type for up to one hour after sign-in.
4. **The gateways (green)** check the token and signature on each request.
   The model gateway forwards the prompt to a [mock model](docs/glossary.md#mock-llm)
   (a stand-in) or to Bedrock. The MCP gateway uses its own secret to call
   the mock tool server. These destinations are grey. Not drawn: GitHub's tool
   server, which the MCP gateway calls with a GitHub token kept for the signed-in
   user when the [tool policy names it](docs/concepts/two-tool-servers.md).

In the local lab, every box runs on one Mac. The colours show where each part
would sit in a real deployment.

The broker normally keeps the session's DPoP key in memory.
With `--secure-signer PATH`, a helper signs with a hardware key instead.
The broker uses a separate client key to identify itself at token exchange.

## Components

| # | Component | Code and README | Original design and evidence |
|---|---|---|---|
| 1 | Mock LLM ([Anthropic Messages API](docs/glossary.md#anthropic-messages-api)) | [`components/mock-llm`](components/mock-llm) | [docs](docs/component-01) |
| 2A | Keycloak browser sign-in | [`components/oauth-lab`](components/oauth-lab) | [docs](docs/component-02) |
| 2B | Authorization server and signing keys | [`components/oauth-as`](components/oauth-as) | [docs](docs/component-02) |
| 3 | RFC 8693 token exchange | [`components/oauth-as`](components/oauth-as) | [docs](docs/component-03) |
| 4 | Gateway checks on identity and permissions | [`components/gateway`](components/gateway) | [docs](docs/component-04) |
| 5 | DPoP tokens tied to a key | [`oauth-as/dpop.py`](components/oauth-as/dpop.py), [`gateway`](components/gateway) | [docs](docs/component-05) |
| 6 | macOS and Windows 11 broker | [`components/broker`](components/broker), [Windows code](components/broker/broker_windows.py) | [docs](docs/component-06) |
| 7 | Signing helpers: [Secure Enclave](components/broker/native/SecureSigner.swift) (Swift) and [TPM](components/broker/native/TpmSigner.cs) (C#) | [`components/broker/native`](components/broker/native), [build script](components/broker/native/build_signer.py) | [docs](docs/component-07) |
| 8 | Bedrock integration | [`gateway/bedrock.py`](components/gateway/bedrock.py) | [docs](docs/component-08) |
| — | Mock MCP tool server | [`components/mock-mcp`](components/mock-mcp) | [decision](workflow/decisions/0004-mock-mcp-server-uses-the-official-sdk.md) |
| — | MCP gateway checks tokens and tool permissions | [`gateway/mcp_gateway.py`](components/gateway/mcp_gateway.py), [README](components/gateway/README-mcp.md) | [decision](workflow/decisions/0003-mcp-through-the-broker-with-its-own-tokens.md) |

## Running the lab

**On one Mac**, follow the [quickstart](docs/quickstart.md). In about ten
minutes, Claude Code should get a reply from the mock model using a software
key. You need Docker, Python 3.12 or newer, [uv](https://docs.astral.sh/uv/),
OpenSSL, curl and the Claude Code command `claude` on your `PATH`.
The [MCP guide](components/gateway/README-mcp.md) adds tools.

Keep keys, certificates and records of used proofs outside the repository.
The quickstart uses `~/secure-claude-lab` unless you set `LAB_HOME`.

Each component's README, linked in the table above, says how to run and test
that part. Only the two mocks run on their own; the others use the lab folder
the quickstart makes, so start with the quickstart.

**On AWS**, you use a Mac to [set up one temporary server](deploy/aws/README.md)
for all six services. Laptops connect through encrypted SSH tunnels.
One more laptop, a second Mac or a [Windows 11 laptop running PowerShell](deploy/aws/README-windows.md),
can join. **AWS charges apply.** The guide estimates about 5 cents an hour
for the running host. The host turns itself off after 3 hours, but its disk
costs a few cents a day until you delete the stack, the guide's last step.
Bedrock calls cost extra. For Bedrock, start the broker with
`--text-only --model lab-claude-text`. `--text-only` caps the length of replies
and turns off features Bedrock refuses. Use it even when the
[route allows tool calls](deploy/aws/bedrock.md#a-tool-call-by-a-real-model).

## Documentation

- [Quickstart](docs/quickstart.md) · [Glossary](docs/glossary.md) · [Documentation index](docs/README.md) · [Changelog](CHANGELOG.md)
- Follow [one request](docs/concepts/request-walkthrough.md) through the [authorization server](docs/concepts/authorization-server-walkthrough.md) and [model gateway](docs/concepts/gateway-walkthrough.md). Compare [tokens and modes](docs/concepts/tokens-and-modes.md).
- Trace [Claude Code's tool call](docs/concepts/claude-code-to-tool-server.md), the [MCP request](docs/concepts/mcp-request.md), the [MCP gateway](docs/concepts/mcp-gateway.md), [two tool servers behind it](docs/concepts/two-tool-servers.md) and [what changes on Bedrock](docs/concepts/tool-call-on-bedrock.md).
- Try [an interactive session](docs/concepts/interactive-session.md), [two users](docs/concepts/two-users.md) or [a demo to record](docs/demo.md).
- See [what runs on Windows](docs/concepts/windows-laptop.md) and [what moves to AWS](docs/concepts/servers-on-aws.md).
- Check [the lab's addresses](docs/concepts/addresses.md), [change them](docs/other-addresses.md) [trace a failed request](docs/concepts/when-a-request-fails.md) or see [where the broker can fail](docs/concepts/broker-failure-map.md).

## Tests

Run `uv sync` at the repository root, then `uv run python -m pytest -q` in a
component directory or in `tools`. **A passing run can include skipped tests.**

| Suite | What runs and what skips |
|---|---|
| `mock-llm`, `mock-mcp`, `gateway`, `tools` | All run offline. |
| `oauth-lab` | 23 live tests skip unless `LAB_TLS_DIR` is set. Unset it when Keycloak is down. The rest run offline. |
| `oauth-as` | Offline. On a Mac, 16 Windows-only tests skip. |
| `broker` | 49 hardware tests skip without `SECURE_SIGNER_TEST_BINARY`. Point it at the built helper to run 41 on a Mac with Secure Enclave or all 49 on Windows with a TPM. On a Mac, 17 more tests require Windows. |

On every push and pull request, [continuous integration (CI)](.github/workflows/ci.yml)
runs the offline suites on Linux with Python 3.12 and 3.14. The `test-windows`
job uses both versions for the broker and the tests of files private to the user.
The Windows broker run skips the hardware tests and 44 others. The runner has no TPM.
A separate step tests a helper built to use the Windows software key store.
CI also checks that tests catch deliberate mistakes in the Windows code and helper.

[Property tests](docs/concepts/property-tests.md) try generated inputs.
[Model checking](docs/concepts/model-checking.md) explores event order in a simplified system.

CI checks Python with Ruff (`uv run ruff check`), checks documentation
(`uv run python tools/check_docs.py`), scans for secrets and runs `shellcheck`
on AWS scripts. It rehearses setup in a container without calling AWS.
A separate job runs the newest Claude Code through the broker and the gateways
every day and on every push, with fixed prompts, on Linux
([how it works and what it covers](docs/concepts/claude-code-release-check.md)).
CI does not run live Keycloak or real hardware checks.

## Threat model

**What the design defends against**

- **A stolen gateway token.** In DPoP mode, each request needs a fresh
  [proof](docs/glossary.md#dpop-proof) signed with the token's P-256 key.
  It identifies the token, request method and address. It includes a recent
  challenge from the gateway and an identifier the gateway accepts only once.
- **Using the wrong token.** Gateways check who issued it, its intended
  recipient, type, lifetime, permissions and client. The model gateway rejects
  a DPoP token presented as a [Bearer token](docs/glossary.md#bearer-token)
  and vice versa. The gateway's Bearer mode exists only for comparison: there a
  copied token works on its own.
  The MCP gateway and the model gateway's Bedrock mode require DPoP.
- **AWS credentials on the laptop that runs Claude Code.** On AWS, only the
  gateway host has the credentials it uses for Bedrock, and they are temporary.
  The AWS key used to create the host stays on the Mac that creates it, and that
  key can also call Bedrock.
- **Copying a hardware key to another machine.** The helper creates a new
  private key each session. The hardware won't export it.

**What it does not defend against**

- **Another program running as you** can read Claude Code's session secret,
  use the broker or ask a helper to sign. Hardware does not decide who may ask.
- **An attacker who controls the gateway host, Keycloak or the authorization server.**
- **Leaks of real data.** The lab has no controls to prevent them.
  Use only synthetic identities and prompts.

## Known limitations

[Details and evidence](docs/limitations.md) cover every limit listed here.

- **Lab use only.** Nothing here is production-ready. [From this lab to a real deployment](docs/from-lab-to-deployment.md) says what an organization would keep and what it would replace.
- **The broker's client key sits on the laptop** as an RSA key file, even with hardware signing.
- **The broker runs a demo.** One fixed prompt gets up to five minutes. With `--interactive` you type for up to an hour. The model's built-in tools stay off, but you can run a shell command (`!`) or attach a file (`@`) from Claude Code's prompt, and the result goes to the model.
- **For renewal the broker keeps a Keycloak [refresh token](docs/glossary.md#refresh-token) in memory** for up to an hour. A copy is useless without the session's DPoP key, but in software mode that key is in the same memory.
- **Disabling a user in Keycloak can take up to five minutes to cut off access.** Existing gateway tokens cannot be revoked early.
- **Claude Code saves the conversation on disk** during interactive use. The broker removes the temporary folder on normal exit. A crash can leave it behind.
- **The lab supports one Bedrock route** for text and, with `tool_use`, tool calls. The limit is 10,000 output tokens (pieces of text). Images, thinking and prompt caching are refused. Claude Haiku 4.5 and Claude Sonnet 4.6 have been tried live with tools, and no other model.
- **A Bedrock reply that sends nothing for 15 seconds is ended** by the gateway and the broker, and Claude Code shows "API Error: 504". It happened live with Claude Sonnet 4.6 on a request for a long text.
- **One request at a time.** The broker sends one request at a time, and the Bedrock adapter serves one for all users together: one person's long reply keeps the others out until it ends.
- **A debugger can read the software DPoP key from the broker's memory.** On a Mac this needs the Developer Tools permission.
- **Both signing helpers are unsigned local builds.** They check for screen lock every 250 ms.
- **Keycloak requires a DPoP proof at sign-in, but neither the sign-in code nor the ID token is tied to that key.** For one minute, a copied ID token, together with the broker's client key, can be exchanged once per kind of token. A Keycloak container started before version 0.11.0 does not demand the proof and says nothing about it: delete and recreate it.
- **A streamed Bedrock reply cannot identify which stop sequence matched** if you supplied several ways to end the reply.
- **One sign-in can be exchanged for tokens for one hour per DPoP key.** A new broker run on the same browser sign-in gets a new hour. The server remembers a sign-in for a day, so a sign-in service whose sessions last longer could get a second hour. Bearer-mode tokens have no such limit.
- **Some rules are the broker's alone.** A changed broker still meets the servers' limits on tools, tokens and time. But no server keeps Claude Code's built-in tools off or AWS credentials out of its environment, limits how often you ask, or can tell a hardware key from a software one.
- **The broker recognises a tool call only by its `Mcp-Method` header.** Without it the gateway refuses the call but the broker can still report success.
- **The mock model follows a script** and asks for `lab_echo` if offered, then for one of GitHub's tools if offered. A real model can choose. Ordinary MCP clients cannot use the gateway directly.
- **With GitHub's tool server added, the MCP gateway connects to the internet and holds two real GitHub tokens.** It cannot check that a token is limited to public repositories. What a model writes into a tool call goes to GitHub, and what GitHub returns goes to the model unread.
- **The daily check with the newest Claude Code covers fixed prompts on Linux only.** A typed session and Windows are tried by hand.
- **One AWS host holds the token signing key, sign-in service and AWS role.** Whoever controls that host controls all three.
- **On AWS, tunnel and client keys belong to a laptop.** Either synthetic user can sign in with either laptop's keys.
- **No mutual TLS.** HTTPS verifies the server's certificate only (on AWS, inside the SSH tunnel).
- **All services listen on [loopback](docs/glossary.md#loopback) only** (`127.0.0.1`). `--addresses FILE` changes names and ports. The browser returns to `127.0.0.1:8766` regardless. Splitting services across hosts is unsupported.
- **Each helper signs only for the four addresses built into it.** The broker refuses a helper built for other addresses, but nothing stops a person from building one.
- **Windows 11 runs only the laptop side** from PowerShell. SYSTEM and Administrators can read the client key. Signing out or shutting down can leave session files behind. Windows 10, Windows on ARM and `cmd.exe` were not tried.
- **The Windows TPM key has a name in the user's key store.** Another program running as you can delete it. To sign with it, the program also needs a secret that only the helper's memory holds, and a debugger running as you could read that memory. The TPM itself signs on a locked screen; only the helper refuses.
- **On Windows the model sees your user name** in a folder path.

**Four checks remain open.** See the [outstanding checks](docs/limitations.md#checks-that-were-planned-but-not-completed)
on access to the local lab from a second device, a gateway call with a token
and key recovered by a debugger, macOS itself refusing to sign while locked,
and the actual AWS bills.

## How this was built

AI coding assistants helped design, write and test the lab. The project's author approved
the designs and ran live checks with the browser, hardware and AWS.
The project rules require synthetic inputs and forbid claiming a test ran
without evidence.

Components 1–8 followed Design → Review → Approve → Implement → Test → Accept.
The original tool was Codex (ChatGPT, powered by Codex & OWL, version
26.1027.51404) using GPT 6.1 Sol (light). The [original records](docs/README.md#how-it-was-verified)
show the decisions. Components 2–8 entered Git one directory at a time,
so the history misses the intermediate steps.

Claude Code 2.1.330 and Claude Fable 5.2 helped prepare the project for
publication, including an independent code review.
See the [agent permissions](.claude/settings.json) and [instructions](CLAUDE.md).

Today the [workflow](.claude/skills/swe-workflow/SKILL.md) calls for human
approval of specifications, risky plans and irreversible steps.
The [project rules](workflow/PROJECT.md) describe required checks, including
deliberately weakening security checks to see whether tests fail.
The [roadmap](workflow/ROADMAP.md) lists planned work.
[Release folders](workflow/releases) record past work.
The [Tests](#tests) section explains what runs automatically.

## License

[MIT](LICENSE). To report a vulnerability, see [SECURITY.md](SECURITY.md).
