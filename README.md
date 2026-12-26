# Secure Claude Code – MCP & LLM Gateway

If someone copies an AI assistant's pass to a service, can they use it too?
This lab shows how to make a stolen pass useless on its own.
For each request, the service also asks for a fresh digital signature.

**Who it is for:** engineers and security architects who want a worked example of
keeping an AI coding assistant's credentials off the laptop it runs on. It is
written to be read and run, not deployed.

**Start here:** watch [the idea in three minutes](#the-idea-in-three-minutes),
look at [the whole lab in one picture](docs/concepts/the-whole-lab.md), then run
it on one Mac with the [quickstart](docs/quickstart.md), about ten minutes. The
[documentation index](docs/README.md) has everything else in a reading order.

> **This is a learning lab, not a product.** Use only synthetic identities,
> made-up data and disposable keys. Never use patient data, production tokens
> or enterprise secrets. Read [Known limitations](#known-limitations) first.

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
also stand in front of [GitHub's own tool server](components/gateway/README-mcp.md#add-githubs-tool-server),
with a GitHub token for each user that never reaches the laptop. Those two
tokens, which read public repositories only, are the one real thing the local
lab can hold.

## The idea in three minutes

Follow a thief who copies a token. The video shows what stops the thief,
where the protection ends and which standards the story illustrates.

[![A night street with a house, a thief's room and a guarded gate, under the title Secure Claude Code – MCP & LLM Gateway. Select to watch the video.](docs/media/secure-claude-code-explainer-poster.jpg)](https://chief-builder.github.io/explainers/secure-claude-code/the-idea-in-three-minutes/)

Select the picture to watch the video
(3 minutes 22 seconds, with captions and narration).
The [documentation index](docs/README.md#watch) lists thirteen more videos.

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

**On AWS**, you use a Mac to [set up two temporary servers](deploy/aws/README.md)
for the six services. With two servers this has not been run on AWS yet; the guide
links the one-server steps that have. Laptops connect through encrypted SSH tunnels.
One more laptop, a second Mac or a [Windows 11 laptop running PowerShell](deploy/aws/README-windows.md),
can join. **AWS charges apply.** The guide estimates about 10 cents an hour
for the two running hosts. Each turns itself off after 3 hours, but its disk
costs a few cents a day until you delete the stack, the guide's last step.
Bedrock calls cost extra. For Bedrock, start the broker with
`--text-only --model lab-claude-text`. `--text-only` caps the length of replies
and turns off features Bedrock refuses. Use it even when the
[route allows tool calls](deploy/aws/bedrock.md#a-tool-call-by-a-real-model).

## Documentation

The [documentation index](docs/README.md) lists every page in four parts: Run,
Understand, Watch and Evidence, with a reading order for someone new. The
[glossary](docs/glossary.md) explains each term, and the
[changelog](CHANGELOG.md) says what each release changed.

## Tests

Run `uv sync` at the repository root, then `uv run python -m pytest -q` in a
component directory or in `tools`. **A passing run can include skipped tests:**
the live Keycloak tests, the hardware tests and the Windows-only tests skip
unless their conditions are met, and each component's README says how many and
how to run them.

On every push and pull request, [continuous integration (CI)](.github/workflows/ci.yml)
runs the offline suites on Linux and, for the laptop side, on Windows; checks
the code, the documentation and the AWS scripts; scans for secrets; and
rehearses the AWS host's set-up in a container without calling AWS. A separate
job runs the newest Claude Code through the broker and the gateways every day
([what it covers](docs/concepts/claude-code-release-check.md)). CI does not run
live Keycloak or real hardware checks.

The lab also tests its own tests:
[property tests](docs/concepts/property-tests.md) try generated inputs and
[model checking](docs/concepts/model-checking.md) explores every order of
events in a simplified system; in both, a check is weakened on purpose to see
a test fail.

## Threat model

In short. The [threat model](docs/threat-model.md) names each attacker, the
check that stops them and the test that shows it.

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
- **Text that steers the model.** What a tool returns, for example a file from
  GitHub, goes to the model unread.
- **Leaks of real data.** The lab has no controls to prevent them.
  Use only synthetic identities and prompts.

## Known limitations

One line each. [Details and evidence](docs/limitations.md) cover every limit listed here.

- **Lab use only.** Nothing here is production-ready; [from this lab to a real deployment](docs/from-lab-to-deployment.md) says what an organization would keep and replace.

The rest are in five groups, the ones about security first.

**Who can get a key or a token**

- **The broker's client key sits on the laptop** as an RSA key file, even with hardware signing.
- **Neither the sign-in code nor the ID token is tied to the DPoP key:** for one minute a copied ID token, with the broker's client key, can be exchanged.
- **A debugger can read the software DPoP key from the broker's memory.**
- **For renewal the broker keeps a Keycloak [refresh token](docs/glossary.md#refresh-token) in memory** for up to an hour.
- **One sign-in can be exchanged for tokens for one hour per DPoP key,** and a new broker run gets a new hour.
- **Disabling a user in Keycloak can take up to five minutes to cut off access.**
- **On AWS, tunnel and client keys belong to a laptop,** not to a person.
- **Both signing helpers are unsigned local builds.**
- **Each signing helper signs only for the four addresses built into it.**

**What a server or a host is trusted with**

- **One AWS host holds the token signing key, the sign-in service and the AWS role.**
- **With GitHub's tool server added, the MCP gateway connects to the internet and holds two real GitHub tokens.**
- **Some rules are the broker's alone:** no server keeps Claude Code's built-in tools off, limits how often you ask, or can tell a hardware key from a software one.
- **No mutual TLS.** HTTPS verifies the server's certificate only.
- **The broker recognises a tool call only by its `Mcp-Method` header.**

**What the lab does not do**

- **The broker runs a demo:** one fixed prompt, or a typed session of up to an hour in which you can still run a shell command (`!`) or attach a file (`@`).
- **Claude Code saves the conversation on disk** during a typed session; a crash can leave it behind.
- **The lab supports one Bedrock route,** for text and tool calls, tried live with Claude Haiku 4.5 and Claude Sonnet 4.6 only.
- **A Bedrock reply that sends nothing for 15 seconds is ended.**
- **One request at a time,** at the broker and, for all users together, at the Bedrock adapter.
- **A streamed Bedrock reply cannot say which of several stop sequences matched.**
- **The mock model follows a script;** ordinary MCP clients cannot use the gateway directly.
- **All services listen on [loopback](docs/glossary.md#loopback) only;** splitting them across hosts is unsupported.

**On Windows**

- **Windows 11 runs only the laptop side,** from PowerShell.
- **The Windows TPM key has a name in the user's key store,** and another program running as you can delete it.
- **On Windows the model sees your user name** in a folder path.

**What was and was not checked**

- **The daily check with the newest Claude Code covers fixed prompts on Linux only.**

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
The original tool was Codex. The [original records](docs/README.md#how-each-component-was-verified)
show the decisions. Components 2–8 entered Git one directory at a time,
so the history misses the intermediate steps.

Claude Code helped prepare the project for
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
