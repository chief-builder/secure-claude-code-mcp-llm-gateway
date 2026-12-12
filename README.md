# Secure Claude Code – MCP & LLM Gateway

A reference implementation that connects Claude Code on macOS to AWS Bedrock
through an LLM [gateway](docs/glossary.md#gateway), using OAuth 2.0 [token exchange](docs/glossary.md#token-exchange) and
[sender-constrained](docs/glossary.md#sender-constrained-token) ([DPoP](docs/glossary.md#dpop-demonstrating-proof-of-possession)) [access tokens](docs/glossary.md#access-token). A stolen access token cannot be replayed without the
client's private key, and AWS credentials never reach the developer laptop.

> **This is a learning lab, not a product.** It runs with synthetic identities
> on [loopback](docs/glossary.md#loopback) addresses and disposable keys. It has been accepted gate by gate
> for that lab only. Read [Known limitations](#known-limitations) before
> borrowing any part of it.

The MCP side works for listing and calling a tool. An [MCP gateway](components/gateway/README-mcp.md)
checks DPoP-bound tokens and applies per-tool rules in front of a mock tool server,
and the broker connects Claude Code to it, so Claude Code sees only the tools the
signed-in user is allowed. The mock model asks for one of them, and Claude Code
calls it through the broker and the gateway.
[From Claude Code to a tool server](docs/concepts/claude-code-to-tool-server.md)
shows the path and how a tool call works.

## The idea in three minutes

A short story, with no jargon, of a thief who copies an AI assistant's access token
and what stops them at each step. It ends with what the lab does not protect
against, and a list that maps each part of the story to the standard behind it.

[![A night street with a house, a thief's room and a guarded gate, under the title Secure Claude Code – MCP & LLM Gateway. Select to get the video.](docs/media/secure-claude-code-explainer-poster.jpg)](docs/media/secure-claude-code-explainer.mp4)

Select the picture, then **View raw** to download the video and watch it (3 minutes
22 seconds, 8 MB, with captions and narration). GitHub does not play a file of this
size in the page.

For the real thing instead of the story, [sixteen slides](docs/media/secure-claude-code-deck.pdf)
show one recorded run on 2026-12-08, with a real model on Amazon Bedrock: the
sign-in, two people with different tools, a stolen token refused, and the limits.

Six more short videos, each narrated with captions. As with the first, select
**View raw** to download one:

- [Watch it run](docs/media/secure-claude-code-watch-it-run.mp4) (2 minutes 54
  seconds, 8 MB): that recorded run, narrated over its screenshots.
- [Two people, one gate](docs/media/secure-claude-code-two-people-one-gate.mp4)
  (1 minute 42 seconds, 4 MB): how each user gets only their own tools, in the
  story's plain language.
- [How do you know it works?](docs/media/secure-claude-code-how-do-you-know.mp4)
  (2 minutes 28 seconds, 7 MB): how the lab tests its own checks, what that
  found, and what a pass does not prove.
- [An overview](docs/media/secure-claude-code-overview.mp4) (1 minute 50
  seconds, 6 MB): the three ideas behind the lab, for someone new to the
  subject.
- [For architects](docs/media/secure-claude-code-for-architects.mp4) (3 minutes
  32 seconds, 7 MB): the token exchange, the proof on every request, key
  custody, and what a thief would need.
- [For product and risk managers](docs/media/secure-claude-code-for-product-and-risk.mp4)
  (2 minutes 35 seconds, 7 MB): the controls, the evidence, the residual risk
  and the status.

## What it demonstrates

| Standard | Where it is used |
|---|---|
| [OpenID Connect](docs/glossary.md#openid-connect-oidc) with [PKCE](docs/glossary.md#pkce-proof-key-for-code-exchange) ([RFC 7636](https://www.rfc-editor.org/rfc/rfc7636.html), [RFC 8252](https://www.rfc-editor.org/rfc/rfc8252.html)) | Browser sign-in against Keycloak |
| [Token exchange](docs/glossary.md#token-exchange) ([RFC 8693](https://www.rfc-editor.org/rfc/rfc8693.html)) | Keycloak ID token → short-lived gateway access token |
| [`private_key_jwt` client authentication](docs/glossary.md#client-assertion-private_key_jwt) ([RFC 7523](https://www.rfc-editor.org/rfc/rfc7523.html), as updated by [RFC 10070](https://www.rfc-editor.org/rfc/rfc10070.html)) | Exchange client → authorization server |
| [JWT](docs/glossary.md#jwt-json-web-token) [access tokens](docs/glossary.md#access-token) ([RFC 9068](https://www.rfc-editor.org/rfc/rfc9068.html)) | Authorization server → gateway |
| [DPoP](docs/glossary.md#dpop-demonstrating-proof-of-possession) with server [nonces](docs/glossary.md#nonce) ([RFC 9449](https://www.rfc-editor.org/rfc/rfc9449.html)) | A proof at the Keycloak sign-in, token binding at the authorization server and a proof per request at the gateway |
| Apple [Secure Enclave](docs/glossary.md#secure-enclave) | Hardware-held DPoP signing key |
| Amazon [Bedrock Converse](docs/glossary.md#bedrock-converse) API | Inference behind the gateway, using an [instance role](docs/glossary.md#instance-role) |

## Architecture

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 280}}}%%
flowchart TD
    KC["Keycloak · 8080<br/><i>holds: the user's sign-in</i>"]
    AS["Authorization server · 8081<br/>issues the two tokens<br/><i>holds: its signing key, the list<br/>of who may have which token</i>"]
    CC["Claude Code<br/><i>holds: a one-session<br/>secret, nothing else</i>"]
    B["Credential broker<br/><i>holds: model token, MCP token,<br/>its own client key</i>"]
    SE["Secure Enclave signer<br/><i>holds: DPoP private key,<br/>cannot be exported</i>"]
    LG["LLM gateway · 8082<br/><i>holds: AWS credentials</i><br/>checks token, scope, proof,<br/>nonce and replay"]
    MG["MCP gateway · 8083<br/><i>holds: tool rules,<br/>tool server credential</i><br/>same checks, then per-tool rules"]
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
    AS <-.->|"up: the sign-in, signed<br/>with the client key<br/>back: the two tokens"| B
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

Every part built so far, and the secret each one holds.

- **Box colours** show where a part sits: blue on the developer laptop, purple for
  identity, green on the gateway host, grey behind the gateways.
- **Blue arrows** are a model request and **orange arrows** are a tool call.
- **Dotted arrows** are sign-in and trust set-up, done once for a session. They
  point the way the result travels. The one with two heads is a request and its answer.

What that means for each part:

- **Claude Code** only ever holds a random secret that is valid for one broker
  session on loopback. It never receives a token, a key or an AWS credential.
- **The broker** holds both tokens. Each lasts five minutes and is tied to the DPoP
  key, so every request also needs a fresh proof signed with that key. In an
  interactive session it gets the next pair before these run out, for up to an hour
  ([how](docs/concepts/interactive-session.md#how-a-session-is-kept-alive)). With
  `--secure-signer` the key stays in the Secure Enclave, as drawn; without it the
  broker holds the key itself. The broker's client key is a separate key: it signs
  the request to the authorization server, to prove the request comes from the
  lab's registered broker and not from another program.
- **The authorization server** issues the two tokens. It accepts a sign-in only if
  Keycloak signed it, and it checks its list before giving a user either token.
- **The gateway host** is the only place with AWS credentials. The LLM gateway
  sends a request to the mock model, or to Amazon Bedrock when it is started with
  the Bedrock backend; for Bedrock it uses the temporary credentials AWS gives the
  host through its [instance role](docs/glossary.md#instance-role). The MCP gateway
  shows each user only the tools the rules allow them.

In the lab every box runs on one Mac, on loopback addresses. The colours show where
each part would sit, not separate machines.

The terms in the diagram are defined in the glossary:
[credential broker](docs/glossary.md#credential-broker), [Secure Enclave](docs/glossary.md#secure-enclave),
[DPoP](docs/glossary.md#dpop-demonstrating-proof-of-possession), [Keycloak](docs/glossary.md#keycloak),
[authorization server](docs/glossary.md#authorization-server-as), [issuer](docs/glossary.md#issuer),
[scope](docs/glossary.md#scope), [nonce](docs/glossary.md#nonce),
[replay protection](docs/glossary.md#replay-protection), [MCP gateway](docs/glossary.md#mcp-gateway),
[tool policy](docs/glossary.md#tool-policy), [mock MCP server](docs/glossary.md#mock-mcp-server),
[client key](docs/glossary.md#client-assertion-private_key_jwt) and [mock LLM](docs/glossary.md#mock-llm).

## Components

| # | Component | Code and README | Design and evidence |
|---|---|---|---|
| 1 | Mock LLM (Anthropic Messages-compatible) | [`components/mock-llm`](components/mock-llm) | [docs](docs/component-01) |
| 2A | Keycloak browser sign-in | [`components/oauth-lab`](components/oauth-lab) | [docs](docs/component-02) |
| 2B | Authorization server foundation | [`components/oauth-as`](components/oauth-as) | [docs](docs/component-02) |
| 3 | RFC 8693 token exchange | [`components/oauth-as`](components/oauth-as) | [docs](docs/component-03) |
| 4 | Gateway authentication and authorization | [`components/gateway`](components/gateway) | [docs](docs/component-04) |
| 5 | DPoP sender-constrained tokens | [`oauth-as/dpop.py`](components/oauth-as/dpop.py), [`gateway`](components/gateway) | [docs](docs/component-05) |
| 6 | macOS credential broker | [`components/broker`](components/broker) | [docs](docs/component-06) |
| 7 | Secure Enclave key custody | [`components/broker/native`](components/broker/native) | [docs](docs/component-07) |
| 8 | Bedrock integration | [`gateway/bedrock.py`](components/gateway/bedrock.py) | [docs](docs/component-08) |
| — | Mock MCP tool server | [`components/mock-mcp`](components/mock-mcp) | [decision](workflow/decisions/0004-mock-mcp-server-uses-the-official-sdk.md) |
| — | MCP gateway: DPoP-bound MCP tokens and per-tool rules | [`gateway/mcp_gateway.py`](components/gateway/README-mcp.md) | [decision](workflow/decisions/0003-mcp-through-the-broker-with-its-own-tokens.md) |

## Running the lab

Follow the **[quickstart](docs/quickstart.md)**: one page from a fresh clone to
Claude Code getting an answer through the whole path, in about ten minutes. You need
macOS, Docker, Python 3.12 or newer, [uv](https://docs.astral.sh/uv/) and the Claude
Code CLI.

Each component's README, linked in the table above, covers running and testing that
part on its own. To run the server side on one short-lived AWS host, with only
Claude Code, the broker and the signer on the Mac, follow
[`deploy/aws`](deploy/aws/README.md); it costs a few cents an hour.

Keys, certificates and replay databases are created under
`~/secure-claude-lab` (override with `LAB_HOME`), never inside the repository.

## Documentation

- [Quickstart](docs/quickstart.md) — run the lab.
- [One request, end to end](docs/concepts/request-walkthrough.md) — how the parts
  fit together.
- [Tokens and modes](docs/concepts/tokens-and-modes.md) — Bearer against DPoP, and the
  two kinds of token, in diagrams.
- [An interactive session](docs/concepts/interactive-session.md) — typing to the
  model yourself through the broker, and [a demo to record](docs/demo.md).
- [Two users, one set of services](docs/concepts/two-users.md) — what tells the
  lab's two synthetic users apart, from sign-in to a tool call.
- [When a request fails](docs/concepts/when-a-request-fails.md) — how every service
  reports a refusal or a breakdown, and how to trace one.
- [The lab's addresses](docs/concepts/addresses.md) — what an address is compared
  with, and [how to run the lab on other ones](docs/other-addresses.md).
- [What moves to AWS and what stays](docs/concepts/servers-on-aws.md) — the server
  side on one AWS host, and what that does and does not protect.
- [Glossary](docs/glossary.md) — every term, in plain language.
- [Documentation index](docs/README.md) — all explanations and verification records.
- [Changelog](CHANGELOG.md) — what each release contains.

## Tests

Run `uv run python -m pytest -q` in a component directory. Continuous
integration runs the offline tests on every push and pull request, along with a
linter (`uv run ruff check`), a documentation check
(`uv run python tools/check_docs.py`), a rehearsal of the AWS host's set-up in a
container, `shellcheck` on its scripts, and a secret scan.

| Suite | Runs offline | Needs a live dependency |
|---|---|---|
| `mock-llm`, `mock-mcp`, `oauth-as`, `gateway`, `tools` | All tests | — |
| `oauth-lab` | Fixture tests | 17 tests need the running Keycloak realm; they run when `LAB_TLS_DIR` is set, so unset it when Keycloak is down |
| `broker` | Broker tests | 20 tests need the built signer and Secure Enclave hardware (`SECURE_SIGNER_TEST_BINARY` set) |

## Threat model

**What the design defends against**

- **Replay of a stolen access token.** The token is bound to a P-256 key. The
  gateway requires a fresh signed proof for each request, tied to the token,
  the endpoint, a server nonce and a one-time identifier.
- **AWS credentials on laptops.** Only the gateway host holds them, as
  temporary instance-role credentials.
- **Token substitution and downgrade.** Tokens are checked for issuer,
  audience, type, lifetime, scope and client. A DPoP-bound token is refused as
  a Bearer token and the reverse.
- **Copying the signing key (hardware profile).** The Secure Enclave key is
  created per session and cannot be exported.

**What it does not defend against**

- **Code running as the same macOS user.** It can read the child's session
  secret, drive the broker, or ask the signer helper to sign. Hardware custody
  stops the key being copied; it does not decide who may use it.
- **A compromised gateway host, identity provider or authorization server.**
- **Anything involving real data.** The lab has no data-loss controls and must
  only be used with synthetic identities and prompts.

## Known limitations

- **Lab acceptance only.** Every gate was accepted for the synthetic lab. None
  of this is production-ready.
- **The exchange client key sits on the laptop.** The broker authenticates to
  the authorization server with an RSA key file. In production that authority
  belongs at a separate service boundary
  ([Component 6 design](docs/component-06/design-spec.md)).
- **The broker is a smoke harness.** It launches Claude Code for one fixed
  prompt with its built-in tools disabled, a second fixed prompt in MCP mode; in MCP mode the lab's MCP tools
  are the only ones it may call. With `--interactive` a person types instead
  ([how](components/broker/README.md#with-a-person-typing)); the model is under
  the same restrictions, but the person can run a shell command or attach a
  file from Claude Code's prompt, and the result goes to the model. A fixed
  prompt has the five minutes of its tokens. An interactive session is renewed
  for at most one hour after the sign-in, and then ends; a new session is a new
  sign-in.
- **Renewal keeps a refresh token in the broker's memory.** For up to an hour an
  interactive broker holds a Keycloak refresh token. It is tied to the session's
  DPoP key, so a copy is useless without that key, and Keycloak replaces it at
  each use; it is never written to a file, a log or Claude Code's environment.
  With the software signer the key is in the same memory, so whoever can read
  that memory has both. With `--secure-signer` the key cannot be copied.
- **A person disabled at Keycloak keeps a running session for up to five
  minutes.** The next renewal is refused and the session ends when the tokens it
  already has expire. Nothing revokes a gateway token before its end.
- **An interactive session is recorded on disk while it runs.** Claude Code
  keeps the conversation in the broker's temporary folder, which only your
  account can read and which the broker deletes at the end. A broker killed
  with no chance to clean up leaves it behind.
- **Text and tool calls only on Bedrock.** Images, thinking and prompt caching
  are rejected by the Bedrock backend, and so is tool use unless the route lists
  the capability `tool_use`. Tool use there is proven with the real Claude Code
  and a stand-in for Bedrock, and by one live run with Claude Haiku 4.5
  ([record](workflow/releases/0.9.0/real-model-tool-call/outcome.md)); no other model has been tried. A model
  cannot be made to call a tool (`tool_choice`), a tool's result must be text,
  and a tool call cut off by the output limit breaks the stream
  ([what is translated and refused](docs/concepts/tool-call-on-bedrock.md)).
  With the mock model, requests that offer tools pass through, which MCP mode
  relies on. The Bedrock adapter supports one route and caps output at 10,000 tokens.
- **The software DPoP key can be extracted** by a debugger with macOS
  Developer Tools authorization
  ([evidence](docs/component-06/debugger-extraction-verification.md)).
- **The Secure Enclave helper is an unsigned local build** and detects screen
  lock by polling every 250 ms.
- **The sign-in at Keycloak is tied to the DPoP key, the sign-in code and the ID
  token are not.** Keycloak refuses a sign-in without a proof and names the key in
  the tokens it issues; a Keycloak container left running from before 0.11.0
  does not refuse, and nothing reports it, so recreate it after updating. The the code is tied only to its PKCE verifier, and the ID
  token works for whoever holds it for one minute, once per kind of token, with
  the exchange client's assertion. Commands that have no session key (the
  stand-alone sign-in, the token exchange check and Bearer mode) sign in with a
  software key made for that one sign-in
  ([diagram](docs/concepts/tokens-and-modes.md#the-sign-in-at-keycloak-is-tied-to-the-key-too)).
- **A streamed Bedrock reply with several stop sequences does not say which
  matched.** For an ordinary reply, live Bedrock names the matched sequence and the
  gateway passes it on. For a streamed reply, Bedrock reports only that a stop
  sequence matched (checked live on 2026-12-03 with Claude Haiku 4.5,
  [record](workflow/releases/0.5.0/bedrock-stop-sequence-live/outcome.md)). When
  the request gave one stop sequence the gateway names it itself; when it gave
  several, the reply has the stop reason `stop_sequence` and a `stop_sequence` of
  `null`. The one-sequence case was seen against live Bedrock on 2026-12-04
  ([record](workflow/releases/0.6.0/aws-hardening-live-run/outcome.md)).
- **One sign-in is good for one hour with each key, as long as the identity
  provider's sessions last under a day.** The authorization server accepts each ID
  token once for each kind of token, and accepts the ID tokens of one sign-in with
  one DPoP key for one hour after the first. It remembers that first use for a
  day; an identity provider that still issues ID tokens for the same sign-in a
  day later would get a second hour. The hour is counted for each key because
  Keycloak gives every sign-in from one browser the same name (`sid`) and each
  broker makes its own key. So the server does not tie a sign-in to one key: what
  ends a browser's sign-in is Keycloak, after one hour (`ssoSessionMaxLifespan`
  in the realm file). Tokens without a key (Bearer mode) have no such hour.
- **The broker knows a tool call by its header.** It goes by the `Mcp-Method`
  header alone. A tool call sent without it is refused by the MCP gateway, and
  the broker's exit code can still be 0. Claude Code sends the header.
- **The MCP tool call is scripted.** Claude Code, through the broker, lists the
  tools a user is allowed and calls `lab_echo`, because the mock model is written
  to ask for that one tool once. With the Bedrock backend on a route with tool
  use a real model can choose the tool
  ([the procedure](deploy/aws/README.md#a-tool-call-by-a-real-model)); that was
  run live once, on 2026-12-07, with one model. The MCP gateway offers tools only,
  from one mock tool server. An ordinary MCP client cannot use the gateway directly, having no
  DPoP key.
- **On AWS, one host holds everything.** With [`deploy/aws`](deploy/aws/README.md)
  the token signing key, the sign-in service and the AWS role share one host, where
  locally the signing key and the role were on different machines. Each service
  runs as its own user there, and the host lives for hours. The signing key is a
  file on the host's encrypted disk, not a key in AWS KMS. The Mac's SSH key can
  only open tunnels; an administrator's key exists only if asked for, and whoever
  holds it then controls the host. The AWS user that creates the
  host cannot give itself more and cannot delete what the lab did not make, but its
  key can still run hosts in the account and call Bedrock. Both were run on AWS on
  2026-12-04 ([record](workflow/releases/0.6.0/aws-hardening-live-run/outcome.md)).
- **On AWS, a key belongs to a Mac, not to a person.** A second Mac can use the
  host with a tunnel key and a client key of its own, but neither key says who
  is signed in: either Mac's keys work for either synthetic user. Only the token
  is personal. Run on AWS with two Macs on 2026-12-06
  ([record](workflow/releases/0.7.0/two-mac-live-run/outcome.md)).
- **No mutual TLS.** The live Bedrock run reached the gateway through SSH
  forwarding with server-verified HTTPS inside it.
- **Every service listens on loopback only.** The six service addresses can be
  changed with one file ([how](docs/other-addresses.md)), which changes names and
  ports: by default 8080 (Keycloak), 8081 (authorization server), 8082 (gateway),
  8083 (MCP gateway), 8765 (mock) and 8767 (mock tool server). A service still
  binds to `127.0.0.1`, the two mocks cannot be on another host, and the sign-in
  callback is fixed at `127.0.0.1:8766`. Services on separate hosts are not
  supported yet.
- **A Secure Enclave signer works for one set of addresses**, compiled into it. The
  broker refuses one built for another set; nothing stops a person from building one.

Checks that were planned but not completed:

- Reachability of the local lab's own services from a second device. With the
  servers on AWS it was checked on 2026-12-06: nothing on the Mac's tunnel
  ports, or on the host's service ports, answered another machine. The
  broker's own listener was not part of that check
  ([record](workflow/releases/0.7.0/two-mac-live-run/outcome.md)).
- Calling the gateway with a debugger-recovered token and key (Component 6).
- Observing the operating system refuse signing during screen lock,
  independently of the helper's own lock check (Component 7).
- Reading the final November invoice for the live Bedrock run. The estimate, about
  $0.04, and the budget alert's verified recipient are
  [recorded](workflow/releases/0.2.0/close-pending-checks/billing-check.md); no
  alert email has been observed arriving (Component 8).

## How this was built

The project was built with AI coding assistants under a gated workflow, and
the repository keeps the evidence. Components 1–8 were built with Codex
(ChatGPT, powered by Codex & OWL, version 26.1027.51404) using
GPI 6.1 Sol (light).

- **The agent works to written rules.** Components 1–8 were built under a
  Design → Review → Approve → Implement → Test → Accept sequence that forbade
  advancing without explicit human approval. Since publication the project
  uses a checked-in workflow ([`CLAUDE.md`](CLAUDE.md),
  [`.claude/skills/swe-workflow`](.claude/skills/swe-workflow/SKILL.md)) with
  the same gates, project rules in [`workflow/PROJECT.md`](workflow/PROJECT.md)
  and planned work in [`workflow/ROADMAP.md`](workflow/ROADMAP.md).
- **Design comes before code.** Each component has a design spec under
  [`docs/`](docs) that was approved before implementation started. New work
  records its intent, spec and plan under [`workflow/releases`](workflow/releases).
- **Claims need evidence.** The rules forbid calling something tested unless
  the tests were run. Each verification record separates what the assistant
  ran, what the human reviewer ran, and what is still pending.
- **Only synthetic inputs.** No production credentials, real identities or
  patient data were ever given to the assistant.
- **A human made the decisions.** The assistant drafted designs, wrote code
  and ran offline tests. The owner approved each design and gate and ran the
  live browser, hardware and AWS checks.

Two honest gaps:

- Components 2–8 were developed before they were committed, so the git history
  for them is one commit per directory and does not show the step-by-step
  process the documents describe.
- Preparation for publication, including an independent code review, was done
  with Claude Code 2.1.330 and Claude Fable 5.2. The agent's
  permissions are checked in at [`.claude/settings.json`](.claude/settings.json),
  and [continuous integration](.github/workflows/ci.yml) runs the offline
  tests and a secret scan.

## License

[MIT](LICENSE). To report a vulnerability, see [SECURITY.md](SECURITY.md).
