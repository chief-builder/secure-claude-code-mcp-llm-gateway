# Roadmap

The standing document work is drawn from. Intents for new tasks start here; nothing
enters implementation that isn't traceable to a line on this page. Kept current, not
historical — shipped work moves to the root `CHANGELOG.md` when a release is cut.
Every task line names the capability in `workflow/PRODUCT.md` it serves.

## Direction

Extend the lab's identity and token model in two directions, in this order: to MCP
tool servers, first in the local lab; then to a deployment where the identity
services run on AWS instead of the developer's Mac. Alongside, keep the lab easy to
reproduce for someone who was not part of building it, and close the gaps left in
its evidence. It will not become a production
gateway, and it will not handle real identities or data.

## Current release: 0.7.0

Target: not set · Theme: two users, one host — a second synthetic user on a second Mac uses the same AWS host at the same time, each with their own keys and their own identity in every token

| Task | Capability | Status | Artifacts |
|------|------------|--------|-----------|
| second-synthetic-user | Sign-in and token issuance | shipped | [workflow/releases/0.7.0/second-synthetic-user/](releases/0.7.0/second-synthetic-user/) |
| second-mac-on-the-host | Hosted identity services | shipped | [workflow/releases/0.7.0/second-mac-on-the-host/](releases/0.7.0/second-mac-on-the-host/) |
| host-unused-services | Hosted identity services | shipped | [workflow/releases/0.7.0/host-unused-services/](releases/0.7.0/host-unused-services/) |
| two-mac-live-run | Hosted identity services | shipped | [workflow/releases/0.7.0/two-mac-live-run/](releases/0.7.0/two-mac-live-run/) |

What each task is, in the proposed build order. The first is provable in the local
lab; the second and third change the AWS template and host script and are held by
the rehearsal; the last is one AWS session with both Macs that proves them live.
The owner runs every `aws` command and the second Mac's steps.

- **second-synthetic-user** — Today the realm has one user, `synthetic-employee`, and the exchange policy maps that one. Add a second synthetic user to the Keycloak realm and to the exchange policy, with its own mapped identity, and decide whether the two get the same tools from the MCP gateway's policy or different ones, so that the difference between users is visible. Prove it in the local lab with two brokers signed in as the two users at once: each model token and each MCP token carries its own subject, and the MCP gateway's audit lines name the right user for each call. A change to who is issued what: spec approval
- **second-mac-on-the-host** — Let a second Mac use the AWS host. Each Mac gets its own client key registered with the authorization server (the server accepts several; the setup command and the template's `ClientPublicKey` parameter take one), its own tunnel-only SSH key, and its own allowed address in the firewall rule (the template takes one address). The second Mac also needs the four public certificate files, which port 8090 already hands out. Decide how the second person's public keys and address reach the owner, and what the README tells each of the two people to do. A change to who holds which key: plan approval
- **host-unused-services** — Remove or switch off EC2 Instance Connect and the Systems Manager agent on the AWS host, and tag the launch template and the instance profile. On the 0.6.0 live host the two services had no effect, but only because the host's firewall rule keeps Instance Connect's user from the metadata address and the host's role allows the agent nothing; the two resources carry no tag, so a leftover one would not be found by the nothing-left checks. Found in `aws-hardening-live-run`
- **two-mac-live-run** — One AWS session with both Macs, the owner at the AWS commands and at the second Mac. Both users signed in at once through their own tunnels; each token carries its own subject. A key belongs to a Mac and not to a person, so show that plainly too: one Mac's keys with the other user signed in works, and a token issued to one broker does not work with the other broker's key. Check that the host's image has `python3` where `host-setup.sh` looks for it when a second Mac is given. This also does the check deferred since 0.2.0, reachability from a second device, and tries port 22 from an address that is not allowed, which 0.6.0 could only do with a made-up address. Before it, the owner replaces the lab user's policy in the console with the current `deploy/aws/operator-policy.json`, which gained one listing permission. On that host, confirm what `host-unused-services` changed: both packages gone on the real image, the agent's process stopped, no program asked for keys, the launch template's tag, and the two new nothing-left lines. Also read the bills owed from 0.6.0: what AWS charged for the 0.5.0 and 0.6.0 runs and this one, and the November 2026 bill for the 0.2.0 run

## Next release (tentative)

- Make the issuer, Keycloak, gateway and callback addresses configuration instead of constants, the step needed before the services can sit on separate hosts (Hosted identity services)
- Two checks slipped from 0.2.0 because the owner will do them later, left out of every release since by the owner's choice, last confirmed on 2026-12-01: a gateway call with a debugger-recovered token and software key, and the operating system refusing to sign during screen lock. The third, reachability from a second device, was done in 0.7.0's live run for the arrangement on AWS; its local-lab half is on the backlog (Sender-constrained access)

## Backlog

Unscheduled work, one line each with enough context to write an intent later. Anything
discovered mid-task (bugs deferred, debt spotted, ideas) gets filed here instead of
being lost in a conversation. Each line ends with the release it was filed in, so
release planning can tell how long it has waited. Reviewed when planning each release;
pruned without guilt.

- Token refresh so the broker can serve an interactive Claude Code session longer than five minutes (Local credential broker, filed: 0.1.0)
- Reword the `component_03_succeeded` message that `lab_exchange.py init-client` prints during setup, where it reads like a test result (Sign-in and token issuance, filed: 0.1.0)
- Add a type checker; the linter added in 0.2.0 covers names and imports only (Gateway and inference, filed: 0.2.0)
- Make the issuer, Keycloak, gateway and callback addresses configuration instead of constants, in Python and in the Swift signer's endpoint list; a change to accepted security modules, needed before the services can sit on separate hosts (Hosted identity services, filed: 0.2.0)
- Split identity (Keycloak and the authorization server) and the gateway onto separate hosts, so the signing key and the Bedrock role no longer share a machine (Hosted identity services, filed: 0.2.0)
- Turn the components into real packages so a service can be deployed without the whole repository; the units are the identity host and the gateway host (Hosted identity services, filed: 0.2.0)
- A small exchange service next to the authorization server that holds the exchange client's key, so laptops stop holding a long-lived application credential; the broker would send it the ID token and DPoP proof and get the bound token back. Low priority by the owner's choice; needs shaping first, including how the service decides a laptop may ask (Sign-in and token issuance, filed: 0.2.0)
- Tool use in the Bedrock adapter, then a real model choosing to call an MCP tool; needs paid AWS time (MCP gateway, filed: 0.2.0)
- Compare the token flow with MCP's Enterprise-Managed Authorization extension and decide whether to offer it alongside. It decides at the identity provider and takes two token requests where ours takes one; the IETF draft under it allows DPoP-bound grants and tokens, so it need not mean bearer tokens. Keycloak can accept such grants only experimentally and cannot issue them (MCP gateway, filed: 0.2.0)
- Several tool servers behind the MCP gateway. Two designs to choose between: one merged tool list, which needs tool names made unique, a record of which server owns each tool, and an answer for when one server is down; or one address per server, each with its own token audience, which is simpler and gives tighter tokens but means one client entry per server. `server/discover` is unaffected either way. Raised by the owner on 2026-11-27 (MCP gateway, filed: 0.3.0)
- Let an upstream MCP server ask the user for input mid-call (the specification's multi-round-trip requests) and long-lived change notifications; the first gateway version refuses both (MCP gateway, filed: 0.2.0)
- A hardware proof is requested with a blocking call that can wait up to five seconds inside the broker's event loop, so one slow proof stalls every other request the broker is serving. Noticed while planning `signer-failure-reporting`; older than it (Local credential broker, filed: 0.5.0)
- When the Secure Enclave helper answers with a line that is not valid JSON, `HardwareProofClient.request` lets the error out without closing the helper, because that error is not one of the two kinds it catches. Since `signer-failure-reporting` the broker ends the session and reports the request as failed, so nothing is signed again; the helper process is left running until the broker exits. A one-line change to key-handling code, so it needs plan approval. Found by the verifier in `signer-failure-reporting` (Sender-constrained access, filed: 0.5.0)
- Sign the Secure Enclave helper and decide how it authorizes its caller (Sender-constrained access, filed: 0.1.0)
- Stronger verification than examples, in this order; low priority by the owner's choice on 2026-11-30. First, property-based tests with the Hypothesis library: state a rule, such as "no proof is accepted twice" or "no service is built without a named mode", and let the tool generate inputs that try to break it. Second, an automated mutation tool such as mutmut, to do the break-it-on-purpose step across a whole file. Third, one small TLA+ model of the replay and one-time-use logic, where two requests race; it checks the design, not the code, and needs shaping first. A protocol verifier (Tamarin or ProVerif) only if more is wanted after that; Lean was considered and judged out of proportion for a lab (Sender-constrained access, filed: 0.4.0)

- Read the bills, in the AWS billing console: what AWS charged for the 0.5.0, 0.6.0 and 0.7.0 runs, and the November 2026 bill for the 0.2.0 run. Owed since 0.6.0; the owner's to read, and each run's charge appears a day after it (Hosted identity services, filed: 0.7.0)
- Reachability of the local lab's own services from a second device, the half of the 0.2.0 check that `two-mac-live-run` did not do: the lab running on one Mac, a second Mac on a network that lets devices reach each other, and a listener opened on purpose as a control. Left for later by the owner's choice on 2026-12-06 (Sender-constrained access, filed: 0.7.0)
- The gateway's README does not say what a wrong proof key gets: a model token presented with a proof key other than its own is refused with `invalid_dpop_proof`, where a reader may expect `invalid_token`. The walkthrough page shows it; say which name means what in the gateway's README too. Noticed in `two-mac-live-run` (Sender-constrained access, filed: 0.7.0)
- The host rehearsal fails at random on a slow machine: before counting listeners, `deploy/aws/rehearse-checks.sh` waits for four of the five services to answer and not for the mock tool server on port 8767, so that one can still be starting. Seen once, on one of the two runs of pull request 53 (`listeners are exactly five` and `port 8767 is held by lab-tools` failed; the other run passed). Add the fifth service to the wait (Hosted identity services, filed: 0.7.0)

## Debt register

Known structural debt, each with the pain it causes. Feeds the release-planning
conversation alongside features.

- Strict JSON parsing is duplicated in `oauth-lab/oidc.py` and `oauth-as/foundation.py`; a fix to one can miss the other (filed: 0.1.0)
- The Bedrock request is validated twice, once in the gateway and once in the adapter transport (filed: 0.1.0)
- The MCP gateway imports its token, proof and replay checks from `gateway/gateway.py`, a file named after the other gateway. A neutral shared module would be tidier but means rearranging accepted security code with no change in behavior (filed: 0.3.0)
- The mock LLM's tests use a Starlette test client that warns when it falls back to `httpx`. The warning is hidden, not fixed: the MCP SDK brings `httpx2`, which the test client prefers, so those tests now run on `httpx2` and the warning returns if the SDK is ever removed (filed: 0.1.0, updated: 0.3.0)
