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
its evidence. A third direction, set by the owner on 2026-12-07: make the laptop
side work on Windows as well as macOS, so the lab is a guide for an enterprise
whose laptops are mostly Macs with a few Windows machines, and for one where it is
the other way round. It will not become a production
gateway, and it will not handle real identities or data.

## Current release: 0.9.0

Target: not set · Theme: a real model chooses to call a tool — until now the tool path was proven only with a scripted mock model

| Task | Capability | Status | Artifacts |
|------|------------|--------|-----------|
| bedrock-tool-use | Gateway and inference | shipped | [workflow/releases/0.9.0/bedrock-tool-use/](releases/0.9.0/bedrock-tool-use/) |
| real-model-tool-call | MCP gateway | shipped | [workflow/releases/0.9.0/real-model-tool-call/](releases/0.9.0/real-model-tool-call/) |
| mcp-reply-write-failure | MCP gateway | shipped | [workflow/releases/0.9.0/mcp-reply-write-failure/](releases/0.9.0/mcp-reply-write-failure/) |
| broker-deep-body-rewrite | Local credential broker | shipped | [workflow/releases/0.9.0/broker-deep-body-rewrite/](releases/0.9.0/broker-deep-body-rewrite/) |

What each task is, in build order. The first two are the release. The last two are
small fixes left over from 0.8.0 that sit on the path a tool call takes.

- **bedrock-tool-use** — The Bedrock adapter, `components/gateway/bedrock.py`, was text-only. On a route that lists the capability `tool_use` it now carries tool definitions, tool calls and text results between the Anthropic Messages form and Bedrock Converse, for streamed and ordinary replies; any other route refuses tools as before. A streamed call is held until its input is one whole JSON object, a call is passed on only with the stop reason `tool_use`, and a reply can only call a tool that was sent. Proven with the real Claude Code and a stand-in for Bedrock (`manual_claude_check.py --bedrock-mcp`), example tests, four property rules and their mutants; the live call came in `real-model-tool-call`. On the backlog since 0.2.0
- **real-model-tool-call** — A live run in which a model on Bedrock chooses the tool `lab_echo` and Claude Code calls it through the broker and the MCP gateway. Needs paid AWS time, and the owner runs every AWS command. The release cannot close without it. Also needed: the broker's command line refuses `--text-only` together with MCP mode, which this run requires, and that is a change on the broker's local side. Run on 2026-12-07 with Claude Haiku 4.5, for both users. The run found one thing the adapter refused: Bedrock marks every tool call with a member `type` set to `tool_use`; the adapter now accepts that one value. A call cut off by the 128-token limit and a block for thinking were not met and are still refused
- **mcp-reply-write-failure** — A bug fix. A tool server's reply nested just under the JSON reader's limit is read by the MCP gateway, logged as a success, and then cannot be written out: the caller gets a 500 and no failure is logged. The reply is built outside the handler's error handling in `mcp`, `components/gateway/mcp_gateway.py`, and writing needs more stack than reading. Seen by the verifier of `unplanned-error-kinds` at a depth of about 9,970 on Python 3.12 and about 24,770 on 3.14
- **broker-deep-body-rewrite** — A bug fix. A request body with an inline system message and a value nested about 63,000 to 118,000 deep, under the size limit, is read by the broker but cannot be written back: on Python 3.14 the JSON writer raises `RecursionError`, the caller gets a 500 and the log says `invocation_failed`. Nothing is sent to the gateway. `mock_compatible_body` in `components/broker/broker.py`; not seen on Python 3.12. The reader both gateways share got the same fix in `unplanned-error-kinds`. On the broker's local side, so its plan needs approval. Found by the verifier of `broker-infinity-rewrite`

## Next release (tentative)

- **broker-interactive-session** — shipped on 2026-12-08, ahead of the release's planning, for a recorded demo. The broker's `--interactive` option starts Claude Code on the terminal for a person to type, until the token expires; a Bedrock route may allow 10,000 output tokens. Rehearsed live on AWS with a real model and both users. [Task folder](releases/0.10.0/broker-interactive-session/) (Local credential broker)
- Make the issuer, Keycloak, gateway and callback addresses configuration instead of constants, in Python and in the Swift signer's endpoint list; a change to accepted security modules, needed before the services can sit on separate hosts. Doing it before the Windows signing helper is written means that helper is written once (Hosted identity services, filed: 0.2.0)
- Shape Windows support, then build it; see the backlog line (Windows laptops)
- Two checks slipped from 0.2.0 because the owner will do them later, left out of every release since by the owner's choice, last confirmed on 2026-12-01: a gateway call with a debugger-recovered token and software key, and the operating system refusing to sign during screen lock. The third, reachability from a second device, was done in 0.7.0's live run for the arrangement on AWS; its local-lab half is on the backlog (Sender-constrained access)

## Backlog

Unscheduled work, one line each with enough context to write an intent later. Anything
discovered mid-task (bugs deferred, debt spotted, ideas) gets filed here instead of
being lost in a conversation. Each line ends with the release it was filed in, so
release planning can tell how long it has waited. Reviewed when planning each release;
pruned without guilt.

- Say why in the gateway's `bedrock_rejected` log line: a short fixed word for which check refused Bedrock's reply, never content. In the live run of `real-model-tool-call` the log showed that a reply was refused and not why, and finding out took a script on the host that the owner had to run (Gateway and inference, filed: 0.9.0)
- Token refresh so the broker can serve an interactive Claude Code session longer than five minutes (Local credential broker, filed: 0.1.0)
- Windows support for the laptop side: the broker and Claude Code on Windows, a signing helper that holds the DPoP key in the machine's Trusted Platform Module (TPM) as the Secure Enclave helper does on a Mac, PowerShell instructions beside the zsh ones, a Windows runner in CI and a live run on a real Windows machine. The server side stays as it is. Needs shaping first; open questions: whether the owner has a Windows machine with a TPM, and whether native Windows is the target or Windows Subsystem for Linux is enough, which would likely mean a software key. The helper is key-handling code, so its plan needs approval. Raised by the owner on 2026-12-07 (Windows laptops, filed: 0.9.0)
- Reword the `component_03_succeeded` message that `lab_exchange.py init-client` prints during setup, where it reads like a test result (Sign-in and token issuance, filed: 0.1.0)
- Add a type checker; the linter added in 0.2.0 covers names and imports only (Gateway and inference, filed: 0.2.0)
- Split identity (Keycloak and the authorization server) and the gateway onto separate hosts, so the signing key and the Bedrock role no longer share a machine (Hosted identity services, filed: 0.2.0)
- Turn the components into real packages so a service can be deployed without the whole repository; the units are the identity host and the gateway host (Hosted identity services, filed: 0.2.0)
- A small exchange service next to the authorization server that holds the exchange client's key, so laptops stop holding a long-lived application credential; the broker would send it the ID token and DPoP proof and get the bound token back. Low priority by the owner's choice; needs shaping first, including how the service decides a laptop may ask (Sign-in and token issuance, filed: 0.2.0)
- Compare the token flow with MCP's Enterprise-Managed Authorization extension and decide whether to offer it alongside. It decides at the identity provider and takes two token requests where ours takes one; the IETF draft under it allows DPoP-bound grants and tokens, so it need not mean bearer tokens. Keycloak can accept such grants only experimentally and cannot issue them (MCP gateway, filed: 0.2.0)
- Several tool servers behind the MCP gateway. Two designs to choose between: one merged tool list, which needs tool names made unique, a record of which server owns each tool, and an answer for when one server is down; or one address per server, each with its own token audience, which is simpler and gives tighter tokens but means one client entry per server. `server/discover` is unaffected either way. Raised by the owner on 2026-11-27 (MCP gateway, filed: 0.3.0)
- Let an upstream MCP server ask the user for input mid-call (the specification's multi-round-trip requests) and long-lived change notifications; the first gateway version refuses both (MCP gateway, filed: 0.2.0)
- A hardware proof is requested with a blocking call that can wait up to five seconds inside the broker's event loop, so one slow proof stalls every other request the broker is serving. Noticed while planning `signer-failure-reporting`; older than it (Local credential broker, filed: 0.5.0)
- When the Secure Enclave helper answers with a line that is not valid JSON, `HardwareProofClient.request` lets the error out without closing the helper, because that error is not one of the two kinds it catches. Since `signer-failure-reporting` the broker ends the session and reports the request as failed, so nothing is signed again; the helper process is left running until the broker exits. A one-line change to key-handling code, so it needs plan approval. Found by the verifier in `signer-failure-reporting` (Sender-constrained access, filed: 0.5.0)
- Sign the Secure Enclave helper and decide how it authorizes its caller. Today the key cannot be copied off the Mac, but the helper signs for whoever started it, so code running as the same user during a live session can get a request signed. Five pieces: sign the helper with the hardened runtime and have Apple notarize it; create the key in a keychain access group that only programs signed by the same team may use, which means packaging the helper in an app bundle with a provisioning profile; turn the helper into an XPC service that checks its caller's code signature; give the broker a signature to check, which is the large piece, because the broker is a Python script and what macOS sees is the Python interpreter (rewrite the sensitive part as a native program, freeze the broker into a signed app, or move sign-in and token handling into the helper); and optionally require Touch ID for each session. A paid Apple Developer account is needed for the Developer ID certificate and notarization, that is, for a build that runs on any Mac; a prototype on one Mac may be possible with a free account's short-lived development signing, not yet tried. Still open afterwards: code running as the same user can reach the signed broker through Claude Code's loopback port and its local token. Advised against for this lab as it stands when it was written up on 2026-12-08, and not decided by the owner: it needs a signing identity, tests that cannot run in CI, and an installed app in place of running from source. Key-handling code, so its plan needs approval (Sender-constrained access, filed: 0.1.0, detail added in 0.10.0)
- An automated mutation tool such as mutmut, to do the break-it-on-purpose step across a whole file; what is left of the stronger-verification line after 0.8.0 took its property tests, TLA+ model and Lean proof. A protocol verifier (Tamarin or ProVerif) only if more is wanted after that. Low priority by the owner's choice on 2026-11-30 (Verification evidence, filed: 0.4.0)
- Two functions rely on the reader that runs before them: `prepare` in `bedrock.py` and `mock_compatible_body` in the broker pass on the reader's own errors when given bytes `read_messages` would have refused, and `BedrockTransport.handle_async_request` catches `ValueError`, `TypeError` and `KeyError` around `prepare` but not `FoundationError`. Nothing reaches them that way today. Decide whether each should refuse such bytes itself, so that a later caller cannot forget the reader. Noticed in `verify-properties` (Gateway and inference, filed: 0.8.0)
- Orders of events `verify-tlaplus` did not model or test. If the gateway's main task for a request is cancelled a second time while it is cleaning up, no audit event is written and the connection to the model server may stay open; the verifier showed it with a probe, and the realistic trigger is a server shutting down. Two wrong audit labels were seen by reading only: a client that reads slowly until the 60-second limit is logged as a model-server timeout, and a close that fails during a disconnect is logged as a model-server failure (Gateway and inference, filed: 0.8.0)
- Property rules for the three parsers `verify-properties` left out: `exchange.read_form`, `mcp_gateway.read_request` and `oidc.validate_id_token`. The friend's run left them out too; the example tests cover them (Verification evidence, filed: 0.8.0)
- When a client leaves in the same instant the model server finishes, the cancel can land inside the close of the connection to the model server, and the connection stays taken in the HTTP client's pool of 100 for good: 1 to 5 in 150 such requests on this Mac, none on Linux in Docker. `Invocation.__call__` in `components/gateway/gateway.py`; there before 0.8.0. The `Invocation` model cannot show it, because the close is one step there. Found by the verifier of `audit-success-after-disconnect` (Gateway and inference, filed: 0.8.0)
- Read the bills, in the AWS billing console: what AWS charged for the 0.5.0, 0.6.0 and 0.7.0 runs, and the November 2026 bill for the 0.2.0 run. Owed since 0.6.0; the owner's to read, and each run's charge appears a day after it (Hosted identity services, filed: 0.7.0)
- Reachability of the local lab's own services from a second device, the half of the 0.2.0 check that `two-mac-live-run` did not do: the lab running on one Mac, a second Mac on a network that lets devices reach each other, and a listener opened on purpose as a control. Left for later by the owner's choice on 2026-12-06 (Sender-constrained access, filed: 0.7.0)
- The gateway's README does not say what a wrong proof key gets: a model token presented with a proof key other than its own is refused with `invalid_dpop_proof`, where a reader may expect `invalid_token`. The walkthrough page shows it; say which name means what in the gateway's README too. Noticed in `two-mac-live-run` (Sender-constrained access, filed: 0.7.0)

## Debt register

Known structural debt, each with the pain it causes. Feeds the release-planning
conversation alongside features.

- The test counts quoted in the gateway's, MCP gateway's and authorization server's READMEs (221, 83, 88) are far behind the suites (578, 251); a reader who counts thinks something is missing (filed: 0.10.0)
- Strict JSON parsing is duplicated in `oauth-lab/oidc.py` and `oauth-as/foundation.py`; a fix to one can miss the other (filed: 0.1.0)
- The Bedrock request is validated twice, once in the gateway and once in the adapter transport (filed: 0.1.0)
- The MCP gateway imports its token, proof and replay checks from `gateway/gateway.py`, a file named after the other gateway. A neutral shared module would be tidier but means rearranging accepted security code with no change in behavior (filed: 0.3.0)
- The mock LLM's tests use a Starlette test client that warns when it falls back to `httpx`. The warning is hidden, not fixed: the MCP SDK brings `httpx2`, which the test client prefers, so those tests now run on `httpx2` and the warning returns if the SDK is ever removed (filed: 0.1.0, updated: 0.3.0)
