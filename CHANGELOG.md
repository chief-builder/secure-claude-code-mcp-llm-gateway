# Changelog

What changed in each release, for someone using the lab. Newest first.

## 0.3.0 — MCP tools for Claude Code, under the same protections as model calls

The lab now covers MCP. Claude Code, started by the broker, lists the tools the
signed-in user is allowed and no others, and never holds a credential that works
anywhere but on this Mac for this session. Model calls behave as before.

### For someone running the lab

- **After updating, run `uv sync` again.** One dependency was added, the official
  MCP software kit, used only by the mock tool server.
- **The quickstart is unchanged.** MCP is an optional next step with its own
  instructions, in the [MCP gateway README](components/gateway/README-mcp.md). It
  adds two services, on ports 8083 and 8767.
- **Existing lab folders keep working.** An exchange policy written before this
  release issues model tokens exactly as before, and no MCP tokens until a list of
  users is added to it.
- **A one-command check for Claude Code updates.** In `components/gateway`,
  `uv run python manual_claude_check.py --mcp` runs the installed Claude Code
  through the whole MCP path with no Keycloak and no browser.

### What is new

- **A mock MCP tool server** with two harmless tools, built with the official MCP
  software kit so the gateway is tested against an independent implementation.
- **MCP tokens.** The authorization server issues a second kind of token, for the
  MCP gateway only, from the same sign-in. A model token is refused by the MCP
  gateway and an MCP token by the LLM gateway. MCP tokens are issued only bound to
  a key, never as plain bearer tokens.
- **An MCP gateway.** It checks the token and a fresh proof on every request,
  requires the request's headers to agree with its body, shows each user only the
  tools a policy file allows them, and refuses any other tool exactly as it
  refuses one that does not exist. It forwards requests it builds itself, with its
  own credential, so the user's token never reaches a tool server.
- **MCP mode in the broker.** With one more option the broker also acts as Claude
  Code's MCP server on loopback and relays to the MCP gateway. Claude Code is given
  only the session secret, as before.
- **Client assertions follow RFC 10070,** published in November 2026: they state
  their type. Assertions without a type are still accepted, as the RFC advises.

### What it does not do yet

- **Claude Code lists tools but does not call one.** No model in the lab asks for
  a tool. The lab's test client does call one through the gateway.
- **MCP mode works with the software DPoP key only.** The Secure Enclave signer
  does not yet sign for the MCP gateway's address, and the broker refuses the
  combination.
- **Tools only, from one tool server.** Prompts, resources, streamed replies and
  requests for user input are refused.
- **An ordinary MCP client cannot use the gateway directly.** It needs the broker.

### For someone reading or changing the code

- **Three pages explain MCP in diagrams:** the shape of a request, the gateway's
  checks in order, and the whole path from Claude Code to a tool server. A fourth
  explains tokens and the two modes.
- **Security checks are shown to be tested.** A task that adds one now breaks it on
  purpose and confirms a test fails; the lists are in each task's record.
- **The LLM gateway's token and scope checks take the audience and scope as
  parameters,** so both gateways run the same code.
- **The broker's local checks are one function,** used by both the model path and
  the MCP path.

## 0.2.0 — guardrails, and the next two steps thought through

No change to how the lab behaves. This release adds checks that keep the project
honest, removes a structural shortcut, and records the designs for what comes next.

### For someone running the lab

- **After updating, run `uv sync` again.** Components now find each other through
  the project's installed environment instead of changing the import path at run
  time. Every documented command is unchanged.
- **If you copied only the `gateway` and `oauth-as` folders to another machine**, as
  the original live Bedrock run did, that no longer works on its own. Clone the
  repository there and run `uv sync --locked --no-dev`, or start the gateway with
  `PYTHONPATH=../oauth-as`.
- **The cost of the live Bedrock run is now on record:** about $0.04, with nothing
  left billing.

### For someone reading or changing the code

- **Continuous integration checks the documentation.** A broken link, a link to a
  missing heading, a comment line in a shell block (which the default macOS shell
  rejects when pasted) or a link to a source line number fails the build.
- **Continuous integration lints the Python code** with a small rule set: syntax
  errors, undefined names and unused imports.
- **Tests guard the import path.** They fail if an installed package would shadow
  one of the lab's own modules.
- **The build tool is pinned**, like every other dependency.

### Designs recorded, not yet built

- **Identity services on AWS.** Keycloak, the authorization server and the gateway
  on one AWS host reached by tunnels first, then split onto separate hosts. The
  token-signing key stays a file.
- **An MCP gateway.** Claude Code will reach MCP tool servers through the local
  broker, with its own DPoP-bound tokens and rules per tool, targeting revision
  2026-07-28 of the MCP specification.

The reasoning for each is in `workflow/decisions/`.

### Still open

Three checks planned for this release moved to the next one: reachability from a
second device, a gateway call with a debugger-recovered token, and signing during
screen lock.

## 0.1.0 — first public release

The complete synthetic lab, published as a reference implementation.

### For someone running the lab

- **The whole path works end to end.** Claude Code talks to a local credential
  broker, which signs the user in through Keycloak, exchanges the ID token at a
  separate authorization server for a DPoP-bound gateway token, and calls the LLM
  gateway with a fresh proof per request. The gateway forwards to a mock model or to
  Amazon Bedrock.
- **The DPoP key can live in Apple's Secure Enclave**, where it cannot be copied.
- **One quickstart page** takes a fresh clone to a working lab in about ten minutes.
- **One environment.** `uv sync` at the repository root installs everything.
- **Lab keys live outside the repository**, under `~/secure-claude-lab`.

### Behavior worth knowing about

- The gateway sends an `error` event when a streaming response fails part-way,
  instead of ending the stream as if it had completed.
- The authorization server accepts only its own issuer identifier as the audience of
  a client assertion, following the update to RFC 7523 now in draft.
- The mock model refuses to start without `MOCK_LLM_TOKEN`.
- The Bedrock adapter returns the matched stop sequence. This is covered by offline
  tests only.

### For someone reading the code

- Offline test suites for all five components run in continuous integration on
  Python 3.12 and 3.14, with a secret scan.
- Design specs and verification records for all eight components are under `docs/`,
  indexed in `docs/README.md`.
- A glossary, a request walkthrough and two code walkthroughs explain how the parts
  fit together.

### Known limits

This is a lab, not a product. The root README lists the limits and the checks that
were planned but not completed.
