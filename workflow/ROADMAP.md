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

## Current release: 0.6.0

Target: not set · Theme: harden the AWS host — close what 0.5.0's verification exposed before building further on it

| Task | Capability | Status | Artifacts |
|------|------------|--------|-----------|
| host-rehearsal-script | Hosted identity services | shipped | [workflow/releases/0.6.0/host-rehearsal-script/](releases/0.6.0/host-rehearsal-script/) |
| tunnel-only-ssh-key | Hosted identity services | shipped | [workflow/releases/0.6.0/tunnel-only-ssh-key/](releases/0.6.0/tunnel-only-ssh-key/) |
| operator-permissions-boundary | Hosted identity services | shipped | [workflow/releases/0.6.0/operator-permissions-boundary/](releases/0.6.0/operator-permissions-boundary/) |
| stream-stop-sequence-name | Gateway and inference | shipped | [workflow/releases/0.6.0/stream-stop-sequence-name/](releases/0.6.0/stream-stop-sequence-name/) |
| remaining-error-names | Gateway and inference | shipped | [workflow/releases/0.6.0/remaining-error-names/](releases/0.6.0/remaining-error-names/) |
| aws-hardening-live-run | Hosted identity services | shipped | [workflow/releases/0.6.0/aws-hardening-live-run/](releases/0.6.0/aws-hardening-live-run/) |

What each task is, in the proposed build order. The first makes later changes to
the host script checkable; the last is one AWS session that proves the others live.
The owner runs every `aws` command, as in 0.5.0.

- **host-rehearsal-script** — The rules `deploy/aws/host-setup.sh` keeps (who owns which key, what listens where, who reaches the role's credentials) are held by no test; they were checked by container rehearsals written fresh each time and on live hosts. Put one rehearsal script in the repository that runs the host script's first half in an Amazon Linux container and checks those rules, run by hand and, if it is cheap enough, in continuous integration. Found by the verifier in `aws-single-host`
- **tunnel-only-ssh-key** — Give the Mac a tunnel-only SSH key. Today one key carries the tunnels and signs in as `ec2-user`, which can become root, so control of the Mac during a session is control of the host and its signing key. A second key limited to forwarding the four ports, for a user with no shell, would let the administrator's key leave the Mac once the certificate files are fetched. The 0.2.0 deployment plan proposed the same. A change to who holds which key: plan approval. Found by the verifier in `aws-single-host`
- **operator-permissions-boundary** — The lab's AWS user can make itself more powerful: `deploy/aws/operator-policy.json` must allow creating a role and attaching a policy to it, and nothing limits what that policy says. Add a permissions boundary on the roles it creates, and narrow its EC2 permissions where AWS allows. It cannot be tested without AWS, so it is proven in the last task. Found by the verifier in `aws-single-host`
- **stream-stop-sequence-name** — Name the matched stop sequence in a streamed Bedrock reply. Live Bedrock's streaming API reported that a stop sequence matched but not which, so the gateway returns `stop_sequence: null`; the ordinary API names it. When the caller gave exactly one stop sequence the adapter can name it itself; with several it cannot, short of comparing the text. Correct the offline tests' stand-in to match what live Bedrock sends. Until then `lab_invoke.py --stop-sequence-check` ends in failure against live Bedrock. Seen with one model and one SDK version. Found in `bedrock-stop-sequence-live`
- **remaining-error-names** — Failures still reported under a wrong name or with no log line. A broken connection to the authorization server reaches the MCP gateway's clause for the replay store and is logged `replay_unavailable` where it should be `trust_unavailable`, because `Trust.key` in `components/gateway/gateway.py` handles only the HTTP library's own errors. On the model path an operating-system error is logged as `client_disconnected`. The MCP gateway, the broker's `/mcp` path and the authorization server write no audit line for an unplanned error. None is logged as a success. Part of this is token-validation code: plan approval. Found by the verifiers in `signer-failure-reporting` and `tool-server-error-event`
- **aws-hardening-live-run** — One AWS session, the owner at the AWS commands, that proves the tasks above on a live host: the tunnel-only key, the lab user's narrower permissions, and the stop-sequence probe passing. Before it, the owner creates the policy `secure-claude-lab-host-boundary` from `deploy/aws/host-boundary.json` and replaces the lab user's policy with the current `deploy/aws/operator-policy.json`, both in the console; the template now fails without the first. With the new policy in place, also try what it should refuse: a direct `terminate-instances` on the lab's own host, and a stack whose role carries no boundary. Watch first for three refusals the new conditions could cause: `iam:PassRole` when the instance profile is created, the firewall rule if CloudFormation adds it before the group's tag exists, and the key pair's stored parameter when a stack with an administrator's key is deleted, so include one such stack. Also on that host, for the tunnel-only key: that `ec2-user` accepts no key when none is given, that EC2 Instance Connect and the Systems Manager agent give no other way in, and that the server's settings for the tunnel user are in effect before its key exists. In the same session, what 0.5.0 left unchecked: that port 22 refuses a second address if one is available to test from, the README's `update-stack` command for a changed address, and tags on the launch template and the instance profile. Also record what AWS charged for the 0.5.0 runs and this one, and read the November 2026 bill for the 0.2.0 run, identifying the one key pair left in `us-east-1` from then

## Next release (tentative)

- Two synthetic users on two Macs against the one AWS host, both signed in at once (Hosted identity services)
- The three checks slipped from 0.2.0 because the owner will do them later, left out of every release since by the owner's choice, last confirmed on 2026-12-01: reachability from a second device, a gateway call with a debugger-recovered token and software key, and the operating system refusing to sign during screen lock (Sender-constrained access)

## Backlog

Unscheduled work, one line each with enough context to write an intent later. Anything
discovered mid-task (bugs deferred, debt spotted, ideas) gets filed here instead of
being lost in a conversation. Each line ends with the release it was filed in, so
release planning can tell how long it has waited. Reviewed when planning each release;
pruned without guilt.

- Read the bills and add the figures to the `aws-hardening-live-run` record: what AWS charged for the 0.5.0 runs and the 0.6.0 run, and the November 2026 bill for the 0.2.0 run. The owner's to read in the billing console (Hosted identity services, filed: 0.6.0)
- Tag the launch template and the instance profile that the AWS stack makes; the stack's own tags do not reach them, so a leftover one would not be found by tag. Both are removed with the stack today. Found in `aws-hardening-live-run` (Hosted identity services, filed: 0.6.0)
- Remove or switch off EC2 Instance Connect and the Systems Manager agent on the AWS host. Both are in Amazon's image; on the live host neither had any effect, but only because the host's firewall rule keeps Instance Connect's user from the metadata address and the host's role allows the agent nothing. A change to the host script: rehearsal and a live run. Found in `aws-hardening-live-run` (Hosted identity services, filed: 0.6.0)
- Token refresh so the broker can serve an interactive Claude Code session longer than five minutes (Local credential broker, filed: 0.1.0)
- Reword the `component_03_succeeded` message that `lab_exchange.py init-client` prints during setup, where it reads like a test result (Sign-in and token issuance, filed: 0.1.0)
- Add a type checker; the linter added in 0.2.0 covers names and imports only (Gateway and inference, filed: 0.2.0)
- Two synthetic users on two Macs against one deployment: a second user in the realm and the exchange policy, a client key per Mac registered with the authorization server (the server accepts several; the setup command creates one), tunnel access for the second person, and the lab certificate authorities on the second Mac. Prove it with both signed in at once and each token carrying its own subject (Hosted identity services, filed: 0.2.0)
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

## Debt register

Known structural debt, each with the pain it causes. Feeds the release-planning
conversation alongside features.

- Strict JSON parsing is duplicated in `oauth-lab/oidc.py` and `oauth-as/foundation.py`; a fix to one can miss the other (filed: 0.1.0)
- The Bedrock request is validated twice, once in the gateway and once in the adapter transport (filed: 0.1.0)
- The MCP gateway imports its token, proof and replay checks from `gateway/gateway.py`, a file named after the other gateway. A neutral shared module would be tidier but means rearranging accepted security code with no change in behavior (filed: 0.3.0)
- The mock LLM's tests use a Starlette test client that warns when it falls back to `httpx`. The warning is hidden, not fixed: the MCP SDK brings `httpx2`, which the test client prefers, so those tests now run on `httpx2` and the warning returns if the SDK is ever removed (filed: 0.1.0, updated: 0.3.0)
