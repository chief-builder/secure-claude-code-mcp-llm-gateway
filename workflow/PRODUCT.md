# Product

What this product is for and what it does. The roadmap says what happens next; this
file says why it matters. Grown by the shape playbook; statuses kept true by hygiene.

## Users and what they need

- **Engineers building an LLM gateway.** They want to see how token exchange, DPoP
  and a gateway fit together in running code, with tests they can read. Most public
  material covers one standard at a time.
- **Security architects reviewing such a design.** They want the threat model, the
  limits, and evidence of what was actually verified, so they can judge what carries
  over to their own environment.
- **People learning to build with AI coding tools.** They want to see a gated,
  evidence-based workflow applied to security-sensitive code.

## Capability map

### Sign-in and token issuance

- Keycloak browser sign-in with PKCE — done
- Authorization server metadata and signing keys — done
- RFC 8693 token exchange with one-time use — done
- Client assertions that follow RFC 10070: issuer-only audience and explicit type — done
- Two synthetic users, each with their own identity in every token and their own tools — done
- The Keycloak sign-in itself bound to the DPoP key: every sign-in carries a proof and Keycloak refuses one without. The refresh token from it does not work without the key — done
- An exchange service that keeps the exchange client's key off laptops — idea

### Sender-constrained access

- DPoP-bound access tokens with server nonces and replay protection; a hardware-held DPoP key in Apple Secure Enclave that signs for the Keycloak sign-in, the authorization server and both gateways; and Bearer mode kept as the "without the protection" comparison, started only when asked for by name — done

### Gateway and inference

- Gateway authentication and authorization — done
- Mock LLM backend — done
- AWS Bedrock Converse backend, text — done
- Naming the matched stop sequence in a streamed Bedrock reply, which live Bedrock does not do itself — done for a request with one stop sequence
- Tool use in the Bedrock adapter, on a route that asks for it: tool definitions, calls and text results — done, proven with the real Claude Code and a stand-in for Bedrock, and live with Claude Haiku 4.5 and Claude Sonnet 4.6
- Images and thinking — idea

### Local credential broker

- Single-prompt broker that launches Claude Code — done
- A session a person types in (`--interactive`) — done
- One line in fixed words that says why the broker stopped — done
- A daily check of the broker with the newest Claude Code, fixed prompts on Linux — done
- A session that goes on past five minutes, for at most an hour: the broker gets each next token with a refresh token from Keycloak that is bound to the DPoP key ([decision 0005](decisions/0005-sessions-renewed-with-a-key-bound-keycloak-refresh-token.md)) — done; the longest live session lasted 53 minutes with 17 renewals, with a real model ([record](releases/0.18.0/real-model-long-session/outcome.md))

### MCP gateway

Claude Code calling tools on MCP servers under the user's identity, with tokens that
cannot be replayed and tool-server credentials that never reach the laptop.
Decisions: [MCP through the broker, with its own tokens and per-tool rules](decisions/0003-mcp-through-the-broker-with-its-own-tokens.md);
[one outside tool server, joined with the mock into one list](decisions/0008-an-outside-tool-server-in-one-merged-list.md).

- Tokens for MCP with their own audience and scope, from the existing token exchange — done
- A mock MCP server with harmless tools — done
- MCP gateway: token, DPoP proof and replay checks, then per-tool rules, with a paged tool list joined into one before it is filtered — done
- Broker as the local MCP endpoint for Claude Code, so it lists only the tools a user is allowed — done
- Claude Code really calling a tool, driven by a scripted mock model — done
- A real model on Bedrock choosing to call a tool — done, run live on 2026-12-07 for both users
- GitHub's own tool server beside the mock, in one tool list: a tool has one owner in the policy, each user has a GitHub token of their own that only the gateway holds, and a server that fails does not take the other's tools away — done, run live on 2026-12-18 for both users
- Upstream servers asking the user for input mid-call, and change notifications — idea
- MCP's Enterprise-Managed Authorization extension as an alternative token flow — idea

### Hosted identity services

Keycloak, the authorization server and the gateway running on AWS, so the laptop
holds only Claude Code, the broker and the signing helper. Decisions:
[one host first, then split](decisions/0001-one-aws-host-reached-by-tunnels-first.md);
[the signing key stays a file](decisions/0002-token-signing-key-stays-a-file.md);
[two hosts joined by one tunnel](decisions/0007-two-aws-hosts-joined-by-one-tunnel.md).

- One AWS host with the whole server side (Keycloak, the authorization server, both gateways and the two mocks), created from a template and reached by tunnels, with no component code change — done
- The Mac's SSH key limited to opening tunnels, and no administrator's key on the host unless asked for — done
- The AWS user that creates the host held to the lab's own stack, with a ceiling on any role it creates — done
- The host's set-up rehearsed in a container without AWS, on every pull request — done
- A second Mac on the host, with its own tunnel key, client key and allowed address — done
- The image's two unused ways in from AWS, EC2 Instance Connect and the Systems Manager agent, removed from the host — done
- Two synthetic users on two Macs using one deployment at the same time — done
- Addresses as configuration: the six service addresses come from one file, in Python and in the Swift signer; listeners stay on loopback — done
- Identity services and the gateway on separate hosts, made by one stack and joined by one SSH tunnel that carries the gateways' fetch of the public keys; listeners stay on loopback and no component code changes — in progress: the set-up script makes either host and the two are rehearsed together in containers since 2026-12-23; the stack makes both since 2026-12-26, after a trial on AWS of how it carries the identity host's public pieces; a live run is planned (decision 0007)
- An always-on deployment with real host names, for people without tunnel access — idea

### Windows laptops

The laptop side on Windows as well as macOS, so the lab guides an enterprise with
either mix of machines. Native Windows, from PowerShell, with the server side on
the AWS host; the server side is the same for both. Direction set on 2026-12-07,
shaped on 2026-12-12. Decision:
[native Windows against the AWS host](decisions/0006-windows-laptops-run-natively-against-the-aws-host.md).

- The broker launching Claude Code on Windows with the software DPoP key, joined to the AWS host as a second machine, with PowerShell instructions and a Windows runner in CI — shipped in 0.14.0 ([how](../deploy/aws/README-windows.md))
- A DPoP key held in the machine's Trusted Platform Module, as the Secure Enclave holds it on a Mac — shipped in 0.15.0 ([how](../deploy/aws/README-windows.md#the-key-in-the-tpm))
- The server side on Windows, or the laptop side inside Windows Subsystem for Linux — not planned (decision 0006)

### Verification evidence

What was checked, by which method, and how strong the result is, so that a reader
can judge what the lab's tests do and do not show.

- Example tests, with security checks shown able to fail by breaking them on purpose; for the broker, [every check and its proof is listed](../docs/broker-failure-points.md), with the few that have none — done
- Property-based tests of 48 rules that judge one request at a time, each shown able to fail by a deliberate mistake — done
- A model check of what depends on the order of events, with every result shown on the real code: the shared replay store, the Bedrock worker, a client that disconnects, the broker's relay, the record of a sign-in at the authorization server and an interactive session kept alive by renewal — done
- A machine-checked proof of the replay store's accept-once rule — not planned (decided 2026-12-06: the model check reproduced the one finding it had)

### Documentation

Documentation — done in 0.19.0: a one-page quickstart, task-based component READMEs with tables of their options, a glossary, an index in four parts with a reading order, explanation pages with one picture of the whole lab, a threat-model page, a page of each service's messages, and a page on taking the design to a real deployment. [A review](releases/0.19.0/docs-and-videos-review/report.md) of 2026-12-19 found the pages accurate but hard to enter, with a batch of stale facts; release 0.19.0 acted on its thirteen findings. The videos were made again for 0.19.0 and seven added; they play on the owner's explainers site, with a transcript of each and a page of the facts they state in `docs/media`.

## Not this

- Not a production gateway. It is accepted for a synthetic lab only.
- Not for real identities, production credentials or sensitive data.
- Not a general-purpose proxy: one route, text and tool calls only (no images or thinking), every listener on loopback.
- Not a supported product: no guaranteed fixes or response times.
- Not a gateway for ordinary MCP clients that sign in on their own: those get bearer
  tokens, which is the weakness this project exists to remove.
- Not a front for real tool servers: the lab's mock and one named outside server,
  GitHub's, reached with a token that reads public repositories only. Any other is a
  new decision
  ([decision 0008](decisions/0008-an-outside-tool-server-in-one-merged-list.md)).
