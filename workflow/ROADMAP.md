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

## Current release: 0.5.0

Target: not set · Theme: the identity services run on AWS, after the defects 0.4.0 left are fixed

| Task | Capability | Status | Artifacts |
|------|------------|--------|-----------|
| signer-failure-reporting | Local credential broker | shipped | [workflow/releases/0.5.0/signer-failure-reporting/](releases/0.5.0/signer-failure-reporting/) |
| tool-failure-exit-code | MCP gateway | shipped | [workflow/releases/0.5.0/tool-failure-exit-code/](releases/0.5.0/tool-failure-exit-code/) |
| tool-server-error-event | MCP gateway | shipped | [workflow/releases/0.5.0/tool-server-error-event/](releases/0.5.0/tool-server-error-event/) |
| aws-single-host | Hosted identity services | shipped | [workflow/releases/0.5.0/aws-single-host/](releases/0.5.0/aws-single-host/) |
| bedrock-stop-sequence-live | Gateway and inference | shipped | [workflow/releases/0.5.0/bedrock-stop-sequence-live/](releases/0.5.0/bedrock-stop-sequence-live/) |

What each task is, in the proposed build order. The three fixes come first because
they are small and one of them makes a log line untrue. The AWS design the fourth
follows is [decision 0001](decisions/0001-one-aws-host-reached-by-tunnels-first.md).

- **signer-failure-reporting** — When the Secure Enclave helper dies or refuses during a request, the broker answers 500 with no audit line on the MCP path, and on the model path answers 500 but logs `invocation_succeeded`. Nothing is sent on and the session ends within a moment, so it fails closed; the reply and the log are wrong. Found by the verifier in `signer-mcp-address`. A change to the broker's local boundary: plan approval, then a live hardware run
- **tool-failure-exit-code** — When a tool call fails or is refused in MCP mode, the broker prints the mock model's `MOCK_TOOL_FAILED` reply but exits with code 0, because Claude Code reports the turn as a success. Decide whether the broker should read the tool results in Claude Code's session report and exit non-zero. Found by the verifier in `scripted-mock-model`
- **tool-server-error-event** — An operating-system or runtime error from the connection to the tool server, one that `httpx` does not wrap, is reported by the MCP gateway as 503 with the event `replay_unavailable`, a misleading name. Also add the missing test for closing the tool server's reply when the deadline or a disconnect falls on a second or later page, which a probe showed works. Found by the verifier in `tool-list-paging`
- **aws-single-host** — One AWS host running Keycloak, the authorization server and the gateway on its loopback, created from a template, up only for a session, removed with one command, reached from the Mac by tunnels to the same ports; no component code change. To settle in its spec: template tool, tunnel method (SSH or Systems Manager), instance size, separating the services by operating-system user, keeping the instance role away from the identity processes, mock or Bedrock backend, and the cost ceiling. Needs paid AWS time and the owner at the AWS console; ends with a live run
- **bedrock-stop-sequence-live** — Verify the Bedrock adapter's matched stop sequence against live Bedrock, in the same AWS session as the host; today only offline tests cover it. Filed in 0.1.0

## Next release (tentative)

- Two synthetic users on two Macs against the one AWS host, both signed in at once (Hosted identity services)
- The three checks slipped from 0.2.0 because the owner will do them later, left out of 0.3.0, 0.4.0 and 0.5.0 as well by the owner's choice on 2026-12-01: reachability from a second device, a gateway call with a debugger-recovered token and software key, and the operating system refusing to sign during screen lock (Sender-constrained access)

## Backlog

Unscheduled work, one line each with enough context to write an intent later. Anything
discovered mid-task (bugs deferred, debt spotted, ideas) gets filed here instead of
being lost in a conversation. Each line ends with the release it was filed in, so
release planning can tell how long it has waited. Reviewed when planning each release;
pruned without guilt.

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
- Read the November 2026 AWS bill once it is final and record the figures against the estimate of about $0.04 for the live Bedrock run; at the same time identify the one key pair left in `us-east-1` and delete it if it belonged to the run (Gateway and inference, filed: 0.2.0)
- A hardware proof is requested with a blocking call that can wait up to five seconds inside the broker's event loop, so one slow proof stalls every other request the broker is serving. Noticed while planning `signer-failure-reporting`; older than it (Local credential broker, filed: 0.5.0)
- When the Secure Enclave helper answers with a line that is not valid JSON, `HardwareProofClient.request` lets the error out without closing the helper, because that error is not one of the two kinds it catches. Since `signer-failure-reporting` the broker ends the session and reports the request as failed, so nothing is signed again; the helper process is left running until the broker exits. A one-line change to key-handling code, so it needs plan approval. Found by the verifier in `signer-failure-reporting` (Sender-constrained access, filed: 0.5.0)
- Unplanned errors that are still reported poorly. On the model path an operating-system error is logged as `client_disconnected` and a timeout that did not come from the upstream as a timeout of the upstream. The MCP gateway, the broker's `/mcp` path and the authorization server write no audit line for an unplanned error and answer a bare 500. None is logged as a success. Found by the verifier in `signer-failure-reporting`; the first two are older than it. `tool-server-error-event` fixed the like case in the MCP gateway, a broken connection to the tool server; an unplanned error elsewhere in that gateway still writes no line (Gateway and inference, filed: 0.5.0)
- A broken connection to the authorization server is misnamed the way the tool server's was before `tool-server-error-event`. `Trust.key` in `components/gateway/gateway.py` handles only the HTTP library's own errors, so an operating-system error from that connection reaches the MCP gateway's clause for the replay store: the answer is 503, which is right, and the event is `replay_unavailable` where it should be `trust_unavailable`. A runtime error from it gives a bare 500 with no line. Nothing is forwarded in either case. Token-validation code, so the fix needs plan approval. Found by the verifier in `tool-server-error-event`; older than it (Gateway and inference, filed: 0.5.0)
- On the AWS host, give the Mac a tunnel-only SSH key. Today one key carries the tunnels and signs in as `ec2-user`, which can become root, so control of the Mac during a session is control of the host and its signing key. A second key limited to forwarding the four ports, for a user with no shell, would let the administrator's key leave the Mac once the certificate files are fetched. The 0.2.0 deployment plan proposed the same. Found by the verifier in `aws-single-host` (Hosted identity services, filed: 0.5.0)
- The lab's AWS user can make itself more powerful: `deploy/aws/operator-policy.json` must allow creating a role and attaching a policy to it, and nothing limits what that policy says. A permissions boundary on roles it creates would close this; it needs AWS time to get right. Its EC2 permissions are also account-wide. Found by the verifier in `aws-single-host` (Hosted identity services, filed: 0.5.0)
- Still unchecked on a live AWS host: that port 22 refuses a second address, and the README's `update-stack` command for a changed address. Also tag the launch template and the instance profile, which the `aws-single-host` spec asked for. The restart behaviour on the same list was checked in `bedrock-stop-sequence-live` (Hosted identity services, filed: 0.5.0)
- The rules `deploy/aws/host-setup.sh` keeps (who owns which key, what listens where, who reaches the role's credentials) are held by no test; they were checked by a container rehearsal and on one live host. A rehearsal script in the repository, run by hand or in CI, would keep them (Hosted identity services, filed: 0.5.0)
- Name the matched stop sequence in a streamed Bedrock reply. Live Bedrock's streaming API reported that a stop sequence matched but not which, so the gateway returns `stop_sequence: null`; the ordinary API names it. Seen with one model, Claude Haiku 4.5, and one SDK version; check a second model or a newer SDK before building on it. When the caller gave exactly one stop sequence the adapter can name it itself; with several it cannot, short of comparing the text. Until then `lab_invoke.py --stop-sequence-check` ends in failure against live Bedrock. A change to the Bedrock adapter, with offline tests whose stand-in must be corrected to match what live Bedrock sends. Found in `bedrock-stop-sequence-live` (Gateway and inference, filed: 0.5.0)
- Sign the Secure Enclave helper and decide how it authorizes its caller (Sender-constrained access, filed: 0.1.0)
- Stronger verification than examples, in this order; low priority by the owner's choice on 2026-11-30. First, property-based tests with the Hypothesis library: state a rule, such as "no proof is accepted twice" or "no service is built without a named mode", and let the tool generate inputs that try to break it. Second, an automated mutation tool such as mutmut, to do the break-it-on-purpose step across a whole file. Third, one small TLA+ model of the replay and one-time-use logic, where two requests race; it checks the design, not the code, and needs shaping first. A protocol verifier (Tamarin or ProVerif) only if more is wanted after that; Lean was considered and judged out of proportion for a lab (Sender-constrained access, filed: 0.4.0)

## Debt register

Known structural debt, each with the pain it causes. Feeds the release-planning
conversation alongside features.

- Strict JSON parsing is duplicated in `oauth-lab/oidc.py` and `oauth-as/foundation.py`; a fix to one can miss the other (filed: 0.1.0)
- The Bedrock request is validated twice, once in the gateway and once in the adapter transport (filed: 0.1.0)
- The MCP gateway imports its token, proof and replay checks from `gateway/gateway.py`, a file named after the other gateway. A neutral shared module would be tidier but means rearranging accepted security code with no change in behavior (filed: 0.3.0)
- The mock LLM's tests use a Starlette test client that warns when it falls back to `httpx`. The warning is hidden, not fixed: the MCP SDK brings `httpx2`, which the test client prefers, so those tests now run on `httpx2` and the warning returns if the SDK is ever removed (filed: 0.1.0, updated: 0.3.0)
