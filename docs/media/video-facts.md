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
