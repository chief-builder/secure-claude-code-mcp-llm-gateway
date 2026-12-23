# Facts the videos state

Every number, date and status a video states, with the page or file that backs it.
Check this list when a release changes one of the sources. The videos describe
release 0.19.0. The words of each video are in [the transcripts](transcripts/).

"Spoken" means the narration says it, so a change needs a new recording. "On
screen" means only the picture shows it.

## In several videos

| Fact | Where | Source |
|---|---|---|
| An access token lasts five minutes | Spoken: film, overview, architects, product and risk, run, the whole lab | [Glossary: access token](../glossary.md#access-token) |
| An interactive session is renewed for up to one hour | Spoken: architects, product and risk, run. On screen: film credits | [Glossary: fixed prompt and interactive session](../glossary.md#fixed-prompt-and-interactive-session) |
| The DPoP key can be held in a Mac's Secure Enclave or a Windows laptop's TPM | Spoken: architects, product and risk. On screen: film credits | [Glossary: signing helper](../glossary.md#signing-helper) |
| Each DPoP proof is good for one request | Spoken: film, overview, architects | [Glossary: replay protection](../glossary.md#replay-protection) |
| Only the model gateway's host holds AWS credentials | Spoken: film, overview, architects, product and risk | [Glossary: model gateway](../glossary.md#model-gateway) |
| The exchange client's key is still a file on the laptop | Spoken: film, architects, product and risk, keys in hardware | [Glossary: exchange client](../glossary.md#exchange-client) |

## The idea in three minutes

| Fact | Where | Source |
|---|---|---|
| A real model calling a tool was shown with two models | On screen, credits | [Known limitations](../limitations.md) |

## Watch it run

| Fact | Where | Source |
|---|---|---|
| The run was recorded on 8 December 2026 | Spoken ("early December") and on screen | [The recorded run, as slides](secure-claude-code-deck.pdf) |
| The model was Claude Haiku 4.5 on Amazon Bedrock | Spoken | [The recorded run, as slides](secure-claude-code-deck.pdf) |
| One token was presented five ways; one was accepted and four refused | Spoken | [The recorded run, as slides](secure-claude-code-deck.pdf) |
| In that run the session ended after five minutes; sessions are now renewed for up to an hour | Spoken | [How a typed session works](../concepts/interactive-session.md) |

## Two people, one gate

| Fact | Where | Source |
|---|---|---|
| The lab's own tool server has two tools; one user may use one, the other both | Spoken | [MCP guide](../../components/gateway/README-mcp.md) |
| The MCP gateway can also stand in front of GitHub's tool server, and holds a GitHub token for each user | Spoken | [Two tool servers behind one gateway](../concepts/two-tool-servers.md) |
| The tool policy is a file read once at start, with no roles or groups | Spoken | [MCP guide](../../components/gateway/README-mcp.md) |
| A hidden tool is refused as "Unknown tool" | On screen | [`mcp_gateway.py`](../../components/gateway/mcp_gateway.py) |

## How do you know it works?

| Fact | Where | Source |
|---|---|---|
| 48 rules are checked on generated inputs | On screen. Spoken as "dozens" | [`rules.md`](../../workflow/verification/properties/rules.md) |
| 431 deliberate mistakes are listed, and all are caught | On screen. Spoken as "hundreds" | [`mutants.toml`](../../workflow/verification/properties/mutants.toml); [release record 0.18.0](../../workflow/releases/0.18.0/release-record.md) |
| A nonce is accepted for 60 seconds | Spoken and on screen | [Rules checked on generated inputs](../concepts/property-tests.md) |
| There are six models | Spoken (each is named) and on screen | [Model checking](../concepts/model-checking.md) |
| The models check 24 rules about timing | On screen | [`rules.md`](../../workflow/verification/tlaplus/rules.md) |
| In their first run, in release 0.8.0, the two methods found six defects, all of low severity and all fixed | Spoken | [Rules checked on generated inputs](../concepts/property-tests.md); [Model checking](../concepts/model-checking.md) |
| An independent reviewer made 48 mistakes and the first tests missed 22 | Spoken | [Rules checked on generated inputs](../concepts/property-tests.md) |

## For architects

| Fact | Where | Source |
|---|---|---|
| The standards used: OpenID Connect with PKCE (RFC 7636, RFC 8252), token exchange (RFC 8693), `private_key_jwt` (RFC 7523, updated by RFC 10070), JWT access tokens (RFC 9068), DPoP (RFC 9449), key thumbprints (RFC 7638) | On screen, on the standards slide and on each slide that uses one | [README: the standards behind the steps](../../README.md), [Glossary: key thumbprint](../glossary.md#key-thumbprint-jkt) |
| The lab uses revision 2026-07-28 of the Model Context Protocol | On screen | [Glossary: MCP](../glossary.md#mcp-model-context-protocol) |
| A token and a software DPoP key work for five minutes, or up to an hour with the refresh token from the same memory | Spoken and on screen | [Threat model](../threat-model.md) |
| A refresh token is in the broker's memory during an interactive session | Spoken and on screen | [Glossary: refresh token](../glossary.md#refresh-token) |
| The MCP gateway can call two tool servers, with a credential for each that only it holds | Spoken and on screen | [Two tool servers behind one gateway](../concepts/two-tool-servers.md) |

## For product and risk managers

| Fact | Where | Source |
|---|---|---|
| A person disabled at the identity provider keeps a running session for up to five minutes | Spoken and on screen | [Known limitations](../limitations.md) |
| Working today: real models on Amazon Bedrock calling tools; two users with their own tools; a tool server the lab did not write; sessions renewed for up to an hour; Mac and Windows laptops with the key in hardware; the server side on an AWS host | Spoken and on screen | [`PRODUCT.md`](../../workflow/PRODUCT.md) |
| What a tool returns goes to the model without being inspected | Spoken and on screen | [Threat model](../threat-model.md#what-the-lab-does-not-defend-against) |
| The threat model names the test behind each defence | Spoken and on screen | [Threat model](../threat-model.md) |
| Planned: identity services on a host of their own | Spoken and on screen | [`PRODUCT.md`](../../workflow/PRODUCT.md) |

## Keys held in hardware: Mac and Windows

| Fact | Where | Source |
|---|---|---|
| A debugger read the lab's own software DPoP key out of a process | Spoken and on screen | [Debugger extraction record](../component-06/debugger-extraction-verification.md) |
| The signing helper answers three questions, and none returns the private key | Spoken and on screen | [The signing helper](../concepts/signing-helper.md) |
| The helper writes the whole proof, and only for four addresses built into it | Spoken and on screen | [The signing helper](../concepts/signing-helper.md) |
| One refused request ends the helper and its key; a locked screen ends the session; a key is used for one session | Spoken and on screen | [The signing helper](../concepts/signing-helper.md) |
| On a Mac the key has no name; on Windows it has a name and a random secret that only the helper holds, and the helper deletes it at the end | Spoken and on screen | [The signing helper](../concepts/signing-helper.md); [The laptop side on Windows](../concepts/windows-laptop.md) |
| No server can tell a hardware key from a software one; both helpers are unsigned local builds | Spoken and on screen | [The signing helper](../concepts/signing-helper.md) |
| The real helpers were run on one Mac and one Windows 11 laptop; the screen lock was tried by hand | Spoken and on screen | [The signing helper](../concepts/signing-helper.md) |

## The whole lab in one picture

| Fact | Where | Source |
|---|---|---|
| The lab has twelve parts in three places: four on the laptop, six on the server side (one Mac, or one AWS host), two outside | Spoken and on screen | [The whole lab in one picture](../concepts/the-whole-lab.md) |
| Amazon Bedrock and GitHub's tool server are optional, and are the only connections out of the lab | Spoken and on screen | [The whole lab in one picture](../concepts/the-whole-lab.md) |
| On the laptop and the server side, every service listens on its own machine only | On screen | [The whole lab in one picture](../concepts/the-whole-lab.md) |
| The sign-in ends with two tokens, one for each gateway | Spoken and on screen | [The whole lab in one picture](../concepts/the-whole-lab.md) |
| Who holds what: Claude Code a session secret; the broker the two tokens, its client key and, in a typed session, a refresh token; the signing helper the private key; the model gateway's side the AWS credentials; the MCP gateway the tool servers' secrets and the tool policy | Spoken and on screen | [The whole lab in one picture](../concepts/the-whole-lab.md#who-holds-what) |
| Each token works at one gateway only | Spoken and on screen | [The whole lab in one picture](../concepts/the-whole-lab.md#who-holds-what) |

## From lab to deployment

| Fact | Where | Source |
|---|---|---|
| The video is advice, not a tested procedure; nothing about a larger deployment was built or run in the project | Spoken and on screen | [From this lab to a real deployment](../from-lab-to-deployment.md) |
| Five rules to keep, each resting on a published standard. On screen: RFC 9068, RFC 9449, RFC 7638, RFC 8693 and revision 2026-07-28 of the Model Context Protocol | Spoken and on screen | [From this lab to a real deployment](../from-lab-to-deployment.md#what-to-keep-five-rules) |
| What to replace: Keycloak and its two users, the lab's authorization server and its key file, the exchange client's key file, the single gateway process, the local record of used proofs, terminal logs, the tool policy file, the per-user GitHub tokens in a folder | Spoken and on screen | [From this lab to a real deployment](../from-lab-to-deployment.md#what-to-replace) |
| Also to replace: seven-day certificates with an authority for each service; no server asks the laptop for a certificate | Spoken and on screen | [From this lab to a real deployment](../from-lab-to-deployment.md#what-to-replace) |
| The exchange client's key on the laptop is the lab's first listed limitation | Spoken and on screen | [Known limitations](../limitations.md#who-can-get-a-key-or-a-token) |
| Reaching every laptop: one signed installer, the hardware key as the rule, enforcement on the servers; roll out in rings; Claude Code's managed settings | Spoken and on screen | [From this lab to a real deployment](../from-lab-to-deployment.md#reaching-every-laptop) |
| Not answered: load, the five minutes a disabled person keeps, an unlocked laptop, spending and prompt rules; images, thinking and prompt caching | Spoken and on screen | [From this lab to a real deployment](../from-lab-to-deployment.md#what-the-lab-does-not-answer) |
| An order of work in six steps | Spoken and on screen | [From this lab to a real deployment](../from-lab-to-deployment.md#a-reasonable-order-of-work) |

## A tool server the lab did not write

| Fact | Where | Source |
|---|---|---|
| The MCP gateway stands in front of the lab's mock tool server and GitHub's, and the coding tool sees one address and one list | Spoken and on screen | [Two tool servers behind one gateway](../concepts/two-tool-servers.md) |
| Every secret for a tool server stays at the gateway; it holds one GitHub token for each person, each reading public repositories only | Spoken and on screen | [Two tool servers behind one gateway](../concepts/two-tool-servers.md#who-holds-what) |
| A policy file says which server each tool comes from: two from the mock and three from GitHub's; the gateway does not start if a tool is listed under both servers or neither, or a person has no GitHub token; the two server addresses are in the code | Spoken and on screen | [Two tool servers behind one gateway](../concepts/two-tool-servers.md#the-policy-names-an-owner-for-every-tool) |
| Both servers are asked at once; GitHub's offers 29 tools and the 26 the policy does not name are dropped; a tool counts only when it comes from the server the policy names for it | Spoken and on screen | [Two tool servers behind one gateway](../concepts/two-tool-servers.md#one-list-from-two-servers) |
| For a call the person's rule comes first, then the gateway looks up which server the tool comes from and the call goes there with that person's GitHub token | Spoken and on screen | [Two tool servers behind one gateway](../concepts/two-tool-servers.md#one-call) |
| The GitHub token is chosen by the identity the authorization server signed into the MCP token; in the lab it is a file for each person | Spoken and on screen | [Add GitHub's tool server](../../components/gateway/README-mcp.md#add-githubs-tool-server) |
| For thousands of people: each person's own consent, kept in a secrets manager. Advice, not built or tested in the lab | Spoken and on screen | [From this lab to a real deployment](../from-lab-to-deployment.md) |
| Sent to GitHub: the GitHub token, the tool's name and arguments. Not sent: the lab's token, the proof, the person's name. A model wrote the arguments | Spoken and on screen | [Two tool servers behind one gateway](../concepts/two-tool-servers.md#what-leaves-the-lab) |
| The gateway accepts exactly one event holding one complete result, and refuses a progress message, a second event or a request for input | Spoken and on screen | [Two tool servers behind one gateway](../concepts/two-tool-servers.md#reading-githubs-reply) |
| If GitHub does not answer the person keeps the lab's tools and the failure is logged; if neither answers the request fails; a refused GitHub token costs only that person GitHub's tools | Spoken and on screen | [Two tool servers behind one gateway](../concepts/two-tool-servers.md#when-one-server-fails) |
| Limits: a reply is checked for shape, not words; the gateway cannot check how narrow a token is; these are the only real secrets the lab holds | Spoken and on screen | [Limitations](../limitations.md) |

## When something goes wrong

| Fact | Where | Source |
|---|---|---|
| When a service cannot serve a request it does the same three things: it stops, so a request that fails a check goes no further; it keeps the reply vague on purpose; and it makes the log exact | Spoken and on screen | [When a request fails](../concepts/when-a-request-fails.md#the-rule) |
| The reply carries a status code, a fixed short message and a request ID, and does not say which check failed | Spoken and on screen | [When a request fails](../concepts/when-a-request-fails.md#what-a-failed-reply-looks-like) |
| The log has one line with a precise event name and the same request ID, and never holds a token, a key or a prompt | Spoken and on screen | [When a request fails](../concepts/when-a-request-fails.md#the-rule) |
| 401 no valid credential; 403 valid but not allowed; 502 the service behind this one gave a bad answer, or none; 503 something the service depends on is unavailable; 504 the service behind this one took too long to answer | Spoken and on screen | [When a request fails](../concepts/when-a-request-fails.md#what-a-failed-reply-looks-like) |
| The first request of a session is answered with a 401 and a nonce, and the broker repeats it with a fresh proof: normal operation | Spoken and on screen | [When a request fails](../concepts/when-a-request-fails.md#what-a-failed-reply-looks-like) |
| When a gateway refuses the broker's credential the broker answers 502, and none of the gateway's headers reach the coding tool | Spoken and on screen | [When a request fails](../concepts/when-a-request-fails.md#who-can-fix-it) |
| The MCP gateway answers a problem with the message as a JSON-RPC error with the caller's call ID; a missing credential gets a 401 with a challenge header naming the scope and the metadata address; a tool that ran and failed comes back as a result marked as an error. On screen: JSON-RPC 2.0, RFC 9449, RFC 9728, MCP | Spoken and on screen | [`mcp_gateway.py`](../../components/gateway/mcp_gateway.py) |
| A tool that does not exist and a tool the person may not use get the same answer | Spoken and on screen | [Threat model](../threat-model.md) |
| When the signing helper stops: the session is marked over, nothing is sent to the gateway, the coding tool gets a 503 and a request ID, the log says `signer_unavailable`, and the broker stops the coding tool and says why | Spoken and on screen | [When a request fails](../concepts/when-a-request-fails.md#a-worked-example-the-signer-stops) |
| To find the reason: take the request ID from the reply, search that service's output, read the event name; the broker's line also carries the gateway's own ID | Spoken and on screen | [When a request fails](../concepts/when-a-request-fails.md#finding-out-what-happened) |
| Limits: an unplanned error is a plain 500 with no request ID in the reply; a reply that fails after it has started to stream has no ID in the reply either; for both, the log line is found by the time it happened; logs stay on each service's terminal | Spoken and on screen | [When a request fails](../concepts/when-a-request-fails.md#limits) |

## Who could attack this, and what stops them

| Fact | Where | Source |
|---|---|---|
| Protected: the model and the tools behind the gateways, and the credentials that open them; prompts and replies are not protected, so the lab takes test data only | Spoken and on screen | [Threat model](../threat-model.md#what-is-being-protected) |
| Three lines a credential does not cross: between the coding tool and the broker, the laptop and the servers, the servers and the outside | Spoken and on screen | [Threat model](../threat-model.md#where-trust-changes) |
| A copied token alone is refused: the gateway asks for a proof signed by the token's key, accepts only tokens made for it, and a token lasts five minutes | Spoken and on screen | [Threat model](../threat-model.md#someone-who-copied-a-gateway-token) |
| A captured proof is accepted only once, names its address and its token, and carries a challenge from the gateway that expires | Spoken and on screen | [Threat model](../threat-model.md#someone-who-also-captured-a-proof) |
| A copied sign-in token cannot be exchanged without a statement signed by the broker's own key; a disabled person keeps access for up to five minutes | Spoken and on screen | [Threat model](../threat-model.md#someone-who-copied-a-sign-in-token) |
| The model is given no credential, its built-in tools are off, and the gateway refuses a tool the person may not use; the lab does not read what a tool returns | Spoken and on screen | [Threat model](../threat-model.md#the-model-and-text-that-reaches-it) |
| The gateway decides a person's tools from the name in the signed token, never from the request; the other person's GitHub token is out of reach for the same reason | Spoken and on screen | [Threat model](../threat-model.md#a-lab-user-who-wants-more-than-their-share) |
| A tool server's unnamed tool is dropped, a reply of an unexpected form is refused, and nothing that names the person is sent to it | Spoken and on screen | [Threat model](../threat-model.md#a-tool-server-that-misbehaves) |
| Every service listens on its own machine only, the broker checks each server's certificate, and a log never holds a token or a prompt | Spoken and on screen | [Threat model](../threat-model.md#someone-on-the-network) |
| A hardware key is made inside the chip and cannot be exported; with a software key a debugger can read it | Spoken and on screen | [Threat model](../threat-model.md#someone-who-copies-the-key-to-another-machine) |
| Not stopped: another program running as you, a changed broker, an attacker who controls a server, and too many requests at once | Spoken and on screen | [Threat model](../threat-model.md#what-the-lab-does-not-defend-against) |

## Does it still work with today's Claude Code?

| Fact | Where | Source |
|---|---|---|
| Claude Code updates itself, often several times a week, so the lab can break without anyone touching it | Spoken and on screen | [A new Claude Code release, checked every day](../concepts/claude-code-release-check.md) |
| The broker depends on five things: the options Claude Code is started with, the variables it is given, the form of its model requests and of its tool requests, and the record of the session it prints; none is promised to stay the same | Spoken and on screen | [A new Claude Code release, checked every day](../concepts/claude-code-release-check.md#why-the-lab-can-break-without-anyone-touching-it) |
| A job tries the newest Claude Code against the broker every day, on every push or when a person starts it; it installs the newest release, writes down the version, and needs no account and no secret | Spoken and on screen | [A new Claude Code release, checked every day](../concepts/claude-code-release-check.md#what-the-job-does) |
| Three checks with the real Claude Code and a fixed prompt: text only, tools from both tool servers, and tools through the Bedrock adapter; the step that failed says which path broke | Spoken and on screen | [A new Claude Code release, checked every day](../concepts/claude-code-release-check.md#what-the-job-does) |
| The broker was broken on purpose twice, with a misspelt option and a wrong name in that record; both times the two tool checks failed and the text check passed, so the text check alone would have missed both | Spoken and on screen | [A new Claude Code release, checked every day](../concepts/claude-code-release-check.md#testing-the-check) |
| The job is not required for a merge; when it is red, a red main branch means a new release broke something, otherwise the change did | Spoken and on screen | [A new Claude Code release, checked every day](../concepts/claude-code-release-check.md#why-it-is-not-required-for-a-merge) |
| A green run does not cover a session a person types in, Windows, an option Claude Code quietly ignores, Claude Code's own traffic, or a real model; GitHub can skip a daily run, nothing fails or warns when it does, and the only sign is the date of the last run | Spoken and on screen | [A new Claude Code release, checked every day](../concepts/claude-code-release-check.md#what-a-green-run-does-not-tell-you) |
