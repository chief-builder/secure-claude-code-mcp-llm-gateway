# Documentation

Every page under `docs/` is listed below exactly once, with the guides that live
beside the code. For what the project is and what it does not protect against,
read the [root README](../README.md).

**New here?** Read these four, in this order: [the whole lab in one
picture](concepts/the-whole-lab.md), the [quickstart](quickstart.md),
[one request, end to end](concepts/request-walkthrough.md), and the
[known limitations](limitations.md). The [glossary](glossary.md) explains every
term on the way.

## Run

Guides with commands to paste.

| Document | What it covers |
|---|---|
| [Quickstart](quickstart.md) | Running the whole lab from a fresh clone |
| [Add tools: the MCP gateway](../components/gateway/README-mcp.md) | Start the mock tool server and the MCP gateway, run Claude Code with the tools a user is allowed, and add GitHub's tool server |
| [A session you type in](../components/broker/README.md#with-a-person-typing) | The broker's `--interactive` option: what you see, how the session is kept alive and the ways it ends |
| [Run the lab on other addresses](other-addresses.md) | A second lab on `localhost` and six other ports, from a fresh folder to a tool call |
| [The server side on AWS](../deploy/aws/README.md) | One short-lived AWS host for every service, reached by SSH tunnels: steps 1 to 6, with pages for a real model on Bedrock and a second Mac |
| [A Windows laptop joining the AWS host](../deploy/aws/README-windows.md) | The broker and Claude Code on Windows 11, from PowerShell |
| [A demo to record](demo.md) | A script for a five-minute recording with a real model on AWS and both synthetic users |

Each component's own README, linked from the
[root README](../README.md#components), says how to run and test that part.

## Understand

Explanations of the system as it is now, in a reading order: each group builds
on the one before.

**The shape of it**

| Document | What it covers |
|---|---|
| [The whole lab in one picture](concepts/the-whole-lab.md) | Every part, the three places they run, what each arrow carries, and one table of who holds what. Start here for the shape of the system |
| [Glossary](glossary.md) | Every protocol and project term, in plain language |
| [One request, end to end](concepts/request-walkthrough.md) | A single prompt from sign-in to the model's reply |
| [The replay stores](concepts/replay-stores.md) | What each of the three small databases remembers, for how long, and what a second use gets, in diagrams |
| [The signing helper](concepts/signing-helper.md) | How the broker talks to the program that holds the key in a Secure Enclave or a TPM, what it will and will not sign, and how the key's life ends, in diagrams |
| [Tokens and modes](concepts/tokens-and-modes.md) | Bearer mode against DPoP mode, and the two kinds of token, in diagrams |

**Tools**

| Document | What it covers |
|---|---|
| [From Claude Code to a tool server](concepts/claude-code-to-tool-server.md) | The whole MCP path: one sign-in, what each part holds, how a tool call works, and what Claude Code is told, in diagrams |
| [The MCP gateway, step by step](concepts/mcp-gateway.md) | The path of a tool call, the order of the checks, and how a tool is hidden, in diagrams |
| [The shape of an MCP request](concepts/mcp-request.md) | What Claude Code sends to a tool server, and why each request says the same facts twice, in diagrams |
| [Two tool servers behind one gateway](concepts/two-tool-servers.md) | The mock and GitHub's server in one tool list: who holds which secret, where a call goes, what happens when one fails, and what leaves the lab, in diagrams |
| [Two users, one set of services](concepts/two-users.md) | What tells the lab's two synthetic users apart, from sign-in to a tool call, and how to be the second user on one Mac |

**A real model, a typed session, other machines**

| Document | What it covers |
|---|---|
| [A streamed text reply from Bedrock](concepts/bedrock-text-stream.md) | How the gateway turns Bedrock's stream into the form Claude Code expects: one request at a time, naming the stop sequence that matched, and what the caller sees when Bedrock goes quiet or refuses, in diagrams |
| [A tool call through the Bedrock adapter](concepts/tool-call-on-bedrock.md) | What the gateway changes between Claude Code's form of a tool call and Amazon Bedrock's, and what it refuses, in diagrams |
| [An interactive session](concepts/interactive-session.md) | A person typing to Claude Code through the broker: what differs from a fixed prompt and the three ways a session ends, in diagrams |
| [What moves to AWS and what stays](concepts/servers-on-aws.md) | The server side on one AWS host reached by tunnels: why no code changed, where each secret is made, what got better and worse, and the two hosts the set-up script can now make, with diagrams |
| [The laptop side on Windows](concepts/windows-laptop.md) | The broker and Claude Code on Windows 11: what is the same as on a Mac, what Windows does its own way, and the rule for a private file |
| [The lab's addresses](concepts/addresses.md) | The six addresses in one file: who reads it, what is compared with an address, and what does not change, with a diagram |

**When it goes wrong, and where it stops**

| Document | What it covers |
|---|---|
| [Messages and what to do](messages.md) | Every line a server prints when it will not start and every event it logs when it refuses a request, with what to do about each, and why Claude Code shows 502 for most of them |
| [When a request fails](concepts/when-a-request-fails.md) | How every service reports a refusal or a breakdown: a vague reply, an exact log line, and how to match them, in diagrams |
| [Where the broker can fail, and what stands behind it](concepts/broker-failure-map.md) | The stages of a session and how each can end, how the tests of the broker's checks are themselves tested, and which of its rules a server enforces again, in diagrams |
| [The broker's failure points](broker-failure-points.md) | Every place the broker refuses, gives up or ends: what a person sees, the test that covers it, and the proof that the test can fail |
| [Threat model](threat-model.md) | Who might attack the lab, the check that stops each with the test that shows it, what is out of scope, and which controls no test stands behind, with a diagram of where trust changes |
| [Known limitations](limitations.md) | Every known limit of the lab with its detail and evidence, and the checks that were planned and not done |
| [From this lab to a real deployment](from-lab-to-deployment.md) | For an organization with many people: the five rules to keep, the lab parts to replace, how the laptop side reaches every machine, and what the lab does not answer. Advice, not a tested procedure |

**Through the code**

| Document | What it covers |
|---|---|
| [Authorization server walkthrough](concepts/authorization-server-walkthrough.md) | How a DPoP-bound token is issued, step by step through the code |
| [Gateway walkthrough](concepts/gateway-walkthrough.md) | How a DPoP request is verified, step by step through the code |

## Watch

Videos and slides. A video opens on the
[chief-builder explainers site](https://chief-builder.github.io/explainers/secure-claude-code/),
where it plays with its transcript beside it. The videos describe release 0.19.0.
Each has [a transcript](media/transcripts/) here too, and
[one page lists every fact they state](media/video-facts.md) with its source.

| Document | What it covers |
|---|---|
| [The whole lab in one picture](https://chief-builder.github.io/explainers/secure-claude-code/the-whole-lab/) | A video (2 minutes 55 seconds) of every part of the lab, where each runs, how a sign-in, a model request and a tool call travel between them, and who holds which secret |
| [The idea in three minutes](https://chief-builder.github.io/explainers/secure-claude-code/the-idea-in-three-minutes/) | A video (3 minutes 22 seconds) that follows a thief who copies a token: what stops the thief, and where the protection ends |
| [An overview](https://chief-builder.github.io/explainers/secure-claude-code/an-overview/) | A video (1 minute 54 seconds) of the three ideas behind the lab, for someone new to the subject |
| [Watch it run](https://chief-builder.github.io/explainers/secure-claude-code/watch-it-run/) | A video (2 minutes 54 seconds) of that recorded run, narrated over its screenshots |
| [Two people, one gate](https://chief-builder.github.io/explainers/secure-claude-code/two-people-one-gate/) | A video (2 minutes 6 seconds) of how each of two users gets only their own tools, in plain language |
| [A tool server the lab did not write](https://chief-builder.github.io/explainers/secure-claude-code/a-tool-server-the-lab-did-not-write/) | A video (3 minutes 43 seconds) of how the MCP gateway stands in front of GitHub's tool server: who holds which secret, how one list is made from two servers, which GitHub token a call uses, what leaves the lab, and the limits |
| [When something goes wrong](https://chief-builder.github.io/explainers/secure-claude-code/when-something-goes-wrong/) | A video (3 minutes 57 seconds) of how a refusal or a breakdown is reported: a vague reply, an exact log, what each status means, the MCP gateway's own error formats, and how to find the reason from a request ID |
| [Who could attack this, and what stops them](https://chief-builder.github.io/explainers/secure-claude-code/who-could-attack-this/) | A video (4 minutes 9 seconds) of the threat model, one attacker at a time: what each of eight attackers tries, what stops them, what remains, and what the lab does not stop |
| [Does it still work with today's Claude Code?](https://chief-builder.github.io/explainers/secure-claude-code/todays-claude-code/) | A video (2 minutes 57 seconds) of the daily check that tries the newest Claude Code against the broker: what the broker depends on, the three checks, how the check was itself tested, and what a green run does not tell you |
| [How do you know it works?](https://chief-builder.github.io/explainers/secure-claude-code/how-do-you-know-it-works/) | A video (2 minutes 31 seconds) of how the lab tests its own checks with property tests and model checking, what they found, and what a pass does not prove |
| [For architects](https://chief-builder.github.io/explainers/secure-claude-code/for-architects/) | A video (3 minutes 49 seconds) of the token exchange, the proof on every request, key custody, and what a thief would need |
| [For product and risk managers](https://chief-builder.github.io/explainers/secure-claude-code/for-product-and-risk-managers/) | A video (3 minutes 5 seconds) of the controls, the evidence, the residual risk and the status |
| [From lab to deployment](https://chief-builder.github.io/explainers/secure-claude-code/from-lab-to-deployment/) | A video (3 minutes 39 seconds) of the five rules to keep, the parts to replace, how to reach every laptop and what the lab does not answer. Advice, not a tested procedure |
| [Keys held in hardware: Mac and Windows](https://chief-builder.github.io/explainers/secure-claude-code/keys-in-hardware/) | A video (2 minutes 43 seconds) of how the session key is kept in a Mac's Secure Enclave or a Windows laptop's TPM, what the signing helper will sign, and what hardware does not give you |
| [The recorded run, as slides](media/secure-claude-code-deck.pdf) | Sixteen slides (PDF) of one run of that demo on 2026-12-08: the sign-in, the two sessions, a stolen token refused five ways, the Secure Enclave key, and the limits. The screenshots are from that day; the wording was brought up to date on 2026-12-11 |

## Evidence

How the lab checks itself, and the record of how it was built.

| Document | What it covers |
|---|---|
| [Rules checked on generated inputs](concepts/property-tests.md) | How a rule in plain words becomes a test on thousands of generated inputs, how that test is itself tested, and what a pass means, in diagrams |
| [Every order of events, tried on a model](concepts/model-checking.md) | How timing-dependent code is described as a small model, how a tool tries every order of events in it, and how a result is tied back to the real code, in diagrams |
| [The hosts' set-up, rehearsed without AWS](concepts/host-rehearsal.md) | What the rehearsal of the AWS hosts runs in containers, how it knows a refusal is real, the two hosts joined by their tunnel, and what a passing run does not tell you, in diagrams |
| [A new Claude Code release, checked every day](concepts/claude-code-release-check.md) | What the broker depends on in Claude Code, how a daily job tries the newest release against it, how that job was tested, and what a green run does not tell you, in diagrams |

### How each component was verified

The record of how each component was designed, approved and accepted. These are
history: they describe the system at the time each gate was passed and are not
rewritten when the code changes. Where they disagree with the code, the code is
right.

| Component | Design | Evidence |
|---|---|---|
| 1 — Mock LLM | [Design spec](component-01/design-spec.md) | [Acceptance report](component-01/acceptance-report.md) |
| 2 — Keycloak sign-in and authorization server foundation | [Design spec](component-02/design-spec.md) | [2A acceptance report](component-02/acceptance-report-2a.md), [2B acceptance report](component-02/acceptance-report-2b.md) |
| 3 — Token exchange | [Design spec](component-03/design-spec.md) | [Verification](component-03/verification.md), including the live rerun after publication |
| 4 — Gateway authentication and authorization | [Design spec](component-04/design-spec.md) | [Verification](component-04/verification.md) |
| 5 — DPoP | [Design spec](component-05/design-spec.md) | [Verification](component-05/verification.md) |
| 6 — Credential broker | [Design spec](component-06/design-spec.md) | [Verification](component-06/verification.md), [debugger key extraction](component-06/debugger-extraction-verification.md) |
| 7 — Secure Enclave | [Design spec](component-07/design-spec.md) | [Verification](component-07/verification.md) |
| 8 — Bedrock | [Design spec](component-08/design-spec.md) | [Verification](component-08/verification.md), [deployment and cost plan](component-08/deployment-cost-plan.md) |

The design specs are also the most detailed explanation of *why* each part is built
the way it is. Read them for reasoning; read the pages above for how to use it.

Work done after publication is recorded differently, as an intent, spec and plan per
task under [`workflow/releases`](../workflow/releases).
