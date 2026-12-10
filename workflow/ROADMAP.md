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

## Current release: 0.11.0

Planned on 2026-12-09 · Theme: a person can work in Claude Code through the lab for longer than five minutes

| Task | Capability | Status | Artifacts |
|------|------------|--------|-----------|
| signer-keycloak-endpoint | Sender-constrained access | shipped | [workflow/releases/0.11.0/signer-keycloak-endpoint/](releases/0.11.0/signer-keycloak-endpoint/) |
| broker-token-refresh | Local credential broker | shipped | [workflow/releases/0.11.0/broker-token-refresh/](releases/0.11.0/broker-token-refresh/) |
| bedrock-rejected-reason | Gateway and inference | shipped | [workflow/releases/0.11.0/bedrock-rejected-reason/](releases/0.11.0/bedrock-rejected-reason/) |
| signer-invalid-json-close | Sender-constrained access | in-progress | [workflow/releases/0.11.0/signer-invalid-json-close/](releases/0.11.0/signer-invalid-json-close/) |
| hardware-proof-nonblocking | Local credential broker | backlog | — |

What each task is, in build order. The release closes with a live run on AWS in
which an interactive session lasts longer than five minutes; the owner runs every
AWS command.

- **signer-keycloak-endpoint** — The sign-in at Keycloak carries a DPoP proof, so that what Keycloak issues is bound to the key. The Secure Enclave helper's list of addresses it signs for gains Keycloak's token address, and the software key does the same. Comes first because the refresh token in the next task is only as good as this binding. Starts with a probe that the lab's Keycloak binds a refresh token to the key and refuses a refresh without a proof. Key-handling code, so its plan needs approval. Shaped on 2026-12-09, [decision 0005](decisions/0005-sessions-renewed-with-a-key-bound-keycloak-refresh-token.md)
- **broker-token-refresh** — The main piece. Today an interactive session ends when the five-minute token expires. Shaped on 2026-12-09, [decision 0005](decisions/0005-sessions-renewed-with-a-key-bound-keycloak-refresh-token.md): Keycloak issues a key-bound refresh token at sign-in; before a token runs out the broker asks Keycloak for a fresh ID token and exchanges it as it does the first, for the model token and the MCP token. One sign-in lasts at most one hour. A renewal that fails is tried again while the token is valid, and otherwise the session ends at the token's expiry with a line that says why. The authorization server's rule that a sign-in is accepted once per target becomes one that accepts each fresh ID token once; a probe first settles whether a refreshed ID token still carries the sign-in's nonce. The probe of `signer-keycloak-endpoint` ([record](releases/0.11.0/signer-keycloak-endpoint/probe/README.md)) settled that: it does not, but it carries the same session identifier; Keycloak replaces the refresh token at each use when the realm says so, and enforces the session's length itself. The broker cannot tell a Keycloak that requires a proof from one left running with the old realm, so this task decides whether it should refuse a refresh token that names no key. A change to an accepted security check and to token handling on the broker's local side, so its plan needs approval, and it closes with a live run. On the backlog since 0.1.0
- **bedrock-rejected-reason** — Say why in the gateway's `bedrock_rejected` log line: a short fixed word for which check refused Bedrock's reply, never content. In the live run of `real-model-tool-call` the log showed that a reply was refused and not why, and finding out took a script on the host that the owner had to run. Filed in 0.9.0
- **signer-invalid-json-close** — When the Secure Enclave helper answers with a line that is not valid JSON, `HardwareProofClient.request` lets the error out without closing the helper, because that error is not one of the two kinds it catches. The broker already ends the session and signs nothing more; the helper process is left running until the broker exits, which a long session makes longer. Since `signer-keycloak-endpoint` the helper is also asked during sign-in, and there the same error leaves the browser tab with a dropped connection instead of "Login failed"; the sign-in still fails and nothing is sent to Keycloak. A one-line change to key-handling code, so its plan needs approval. Found by the verifier in `signer-failure-reporting`, filed in 0.5.0
- **hardware-proof-nonblocking** — A hardware proof is requested with a blocking call that can wait up to five seconds inside the broker's event loop, so one slow proof stalls every other request the broker is serving. An interactive session sends requests side by side, so this now shows. On the broker's local side and next to key handling, so its plan needs approval. Filed in 0.5.0

Tentative for the release after that, as before:

- Make the issuer, Keycloak, gateway and callback addresses configuration instead of constants, in Python and in the Swift signer's endpoint list; a change to accepted security modules, needed before the services can sit on separate hosts. Doing it before the Windows signing helper is written means that helper is written once (Hosted identity services, filed: 0.2.0)
- Shape Windows support, then build it; see the backlog line (Windows laptops)
- Two checks slipped from 0.2.0 because the owner will do them later, left out of every release since by the owner's choice, last confirmed on 2026-12-01: a gateway call with a debugger-recovered token and software key, and the operating system refusing to sign during screen lock. The third, reachability from a second device, was done in 0.7.0's live run for the arrangement on AWS; its local-lab half is on the backlog (Sender-constrained access)

## Backlog

Unscheduled work, one line each with enough context to write an intent later. Anything
discovered mid-task (bugs deferred, debt spotted, ideas) gets filed here instead of
being lost in a conversation. Each line ends with the release it was filed in, so
release planning can tell how long it has waited. Reviewed when planning each release;
pruned without guilt.

- Windows support for the laptop side: the broker and Claude Code on Windows, a signing helper that holds the DPoP key in the machine's Trusted Platform Module (TPM) as the Secure Enclave helper does on a Mac, PowerShell instructions beside the zsh ones, a Windows runner in CI and a live run on a real Windows machine. The server side stays as it is. Needs shaping first; open questions: whether the owner has a Windows machine with a TPM, and whether native Windows is the target or Windows Subsystem for Linux is enough, which would likely mean a software key. The helper is key-handling code, so its plan needs approval. Raised by the owner on 2026-12-07 (Windows laptops, filed: 0.9.0)
- Reword the `component_03_succeeded` message that `lab_exchange.py init-client` prints during setup, where it reads like a test result (Sign-in and token issuance, filed: 0.1.0)
- Bring the slide deck (`docs/media/secure-claude-code-deck.pdf`) up to date when the next demo is recorded: it says the helper signs for three addresses, and since `signer-keycloak-endpoint` it is four; it says a session ends after five minutes, and since `broker-token-refresh` an interactive one is renewed for up to an hour. It is a record of the run on 2026-12-08 and true of that day (Sender-constrained access, filed: 0.11.0)
- A throttle that Bedrock sends in the middle of a stream is answered with 502 where a throttle at the start is answered with 429. The AWS library raises it as `EventStreamError` with the code `throttlingException` in lower case, and `sdk_error` in `components/gateway/bedrock.py` knows only `ThrottlingException`. Shown by the verifier of `bedrock-rejected-reason` with hand-built frames, not yet seen live; since that task the log names it `throttled` (Gateway and inference, filed: 0.11.0)
- Add a type checker; the linter added in 0.2.0 covers names and imports only (Gateway and inference, filed: 0.2.0)
- Split identity (Keycloak and the authorization server) and the gateway onto separate hosts, so the signing key and the Bedrock role no longer share a machine (Hosted identity services, filed: 0.2.0)
- Turn the components into real packages so a service can be deployed without the whole repository; the units are the identity host and the gateway host (Hosted identity services, filed: 0.2.0)
- A small exchange service next to the authorization server that holds the exchange client's key, so laptops stop holding a long-lived application credential; the broker would send it the ID token and DPoP proof and get the bound token back. Low priority by the owner's choice; needs shaping first, including how the service decides a laptop may ask (Sign-in and token issuance, filed: 0.2.0)
- Compare the token flow with MCP's Enterprise-Managed Authorization extension and decide whether to offer it alongside. It decides at the identity provider and takes two token requests where ours takes one; the IETF draft under it allows DPoP-bound grants and tokens, so it need not mean bearer tokens. Keycloak can accept such grants only experimentally and cannot issue them (MCP gateway, filed: 0.2.0)
- Several tool servers behind the MCP gateway. Two designs to choose between: one merged tool list, which needs tool names made unique, a record of which server owns each tool, and an answer for when one server is down; or one address per server, each with its own token audience, which is simpler and gives tighter tokens but means one client entry per server. `server/discover` is unaffected either way. Raised by the owner on 2026-11-27 (MCP gateway, filed: 0.3.0)
- Let an upstream MCP server ask the user for input mid-call (the specification's multi-round-trip requests) and long-lived change notifications; the first gateway version refuses both (MCP gateway, filed: 0.2.0)
- Sign the Secure Enclave helper and decide how it authorizes its caller. Today the key cannot be copied off the Mac, but the helper signs for whoever started it, so code running as the same user during a live session can get a request signed. Five pieces: sign the helper with the hardened runtime and have Apple notarize it; create the key in a keychain access group that only programs signed by the same team may use, which means packaging the helper in an app bundle with a provisioning profile; turn the helper into an XPC service that checks its caller's code signature; give the broker a signature to check, which is the large piece, because the broker is a Python script and what macOS sees is the Python interpreter (rewrite the sensitive part as a native program, freeze the broker into a signed app, or move sign-in and token handling into the helper); and optionally require Touch ID for each session. A paid Apple Developer account is needed for the Developer ID certificate and notarization, that is, for a build that runs on any Mac; a prototype on one Mac may be possible with a free account's short-lived development signing, not yet tried. Still open afterwards: code running as the same user can reach the signed broker through Claude Code's loopback port and its local token. Advised against for this lab as it stands when it was written up on 2026-12-08, and not decided by the owner: it needs a signing identity, tests that cannot run in CI, and an installed app in place of running from source. Key-handling code, so its plan needs approval (Sender-constrained access, filed: 0.1.0, detail added in 0.10.0)
- An automated mutation tool such as mutmut, to do the break-it-on-purpose step across a whole file; what is left of the stronger-verification line after 0.8.0 took its property tests, TLA+ model and Lean proof. A protocol verifier (Tamarin or ProVerif) only if more is wanted after that. Low priority by the owner's choice on 2026-11-30 (Verification evidence, filed: 0.4.0)
- Two functions rely on the reader that runs before them: `prepare` in `bedrock.py` and `mock_compatible_body` in the broker pass on the reader's own errors when given bytes `read_messages` would have refused, and `BedrockTransport.handle_async_request` catches `ValueError`, `TypeError` and `KeyError` around `prepare` but not `FoundationError`. Nothing reaches them that way today. Decide whether each should refuse such bytes itself, so that a later caller cannot forget the reader. Noticed in `verify-properties` (Gateway and inference, filed: 0.8.0)
- Orders of events `verify-tlaplus` did not model or test. If the gateway's main task for a request is cancelled a second time while it is cleaning up, no audit event is written and the connection to the model server may stay open; the verifier showed it with a probe, and the realistic trigger is a server shutting down. Two wrong audit labels were seen by reading only: a client that reads slowly until the 60-second limit is logged as a model-server timeout, and a close that fails during a disconnect is logged as a model-server failure (Gateway and inference, filed: 0.8.0)
- Property rules for the three parsers `verify-properties` left out: `exchange.read_form`, `mcp_gateway.read_request` and `oidc.validate_id_token`. The friend's run left them out too; the example tests cover them (Verification evidence, filed: 0.8.0)
- When a client leaves in the same instant the model server finishes, the cancel can land inside the close of the connection to the model server, and the connection stays taken in the HTTP client's pool of 100 for good: 1 to 5 in 150 such requests on this Mac, none on Linux in Docker. `Invocation.__call__` in `components/gateway/gateway.py`; there before 0.8.0. The `Invocation` model cannot show it, because the close is one step there. Found by the verifier of `audit-success-after-disconnect` (Gateway and inference, filed: 0.8.0)
- Read the bills, in the AWS billing console: what AWS charged for the 0.5.0, 0.6.0 and 0.7.0 runs, and the November 2026 bill for the 0.2.0 run. Owed since 0.6.0; the owner's to read, and each run's charge appears a day after it (Hosted identity services, filed: 0.7.0)
- Reachability of the local lab's own services from a second device, the half of the 0.2.0 check that `two-mac-live-run` did not do: the lab running on one Mac, a second Mac on a network that lets devices reach each other, and a listener opened on purpose as a control. Left for later by the owner's choice on 2026-12-06 (Sender-constrained access, filed: 0.7.0)

## Debt register

Known structural debt, each with the pain it causes. Feeds the release-planning
conversation alongside features.

- Strict JSON parsing is duplicated in `oauth-lab/oidc.py` and `oauth-as/foundation.py`; a fix to one can miss the other (filed: 0.1.0)
- The Bedrock request is validated twice, once in the gateway and once in the adapter transport (filed: 0.1.0)
- The MCP gateway imports its token, proof and replay checks from `gateway/gateway.py`, a file named after the other gateway. A neutral shared module would be tidier but means rearranging accepted security code with no change in behavior (filed: 0.3.0)
- The 10,000 output tokens the broker's text-only profile asks for is written twice, in `child_env` in the broker and in `manual_claude_check.py`, and no test ties either to what a route allows; a change to one breaks the offline Claude Code checks without any automated test noticing, as happened before 0.10.0 (filed: 0.10.0)
- The mock LLM's tests use a Starlette test client that warns when it falls back to `httpx`. The warning is hidden, not fixed: the MCP SDK brings `httpx2`, which the test client prefers, so those tests now run on `httpx2` and the warning returns if the SDK is ever removed (filed: 0.1.0, updated: 0.3.0)
