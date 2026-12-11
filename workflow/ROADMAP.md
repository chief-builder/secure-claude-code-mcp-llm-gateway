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

## Current release: 0.12.0

Planned on 2026-12-10 · Theme: the lab's addresses are configuration, so its services can later sit on separate hosts

| Task | Capability | Status | Artifacts |
|------|------------|--------|-----------|
| addresses-as-configuration | Hosted identity services | shipped | [workflow/releases/0.12.0/addresses-as-configuration/](releases/0.12.0/addresses-as-configuration/) |
| mcp-departed-caller | Local credential broker | shipped | [workflow/releases/0.12.0/mcp-departed-caller/](releases/0.12.0/mcp-departed-caller/) |
| bedrock-midstream-throttle | Gateway and inference | shipped | [workflow/releases/0.12.0/bedrock-midstream-throttle/](releases/0.12.0/bedrock-midstream-throttle/) |
| output-limit-one-place | Local credential broker | shipped | [workflow/releases/0.12.0/output-limit-one-place/](releases/0.12.0/output-limit-one-place/) |
| deck-refresh | Sender-constrained access | shipped | [workflow/releases/0.12.0/deck-refresh/](releases/0.12.0/deck-refresh/) |

What each task is, in build order. The owner chose the theme and the four smaller
tasks on 2026-12-10.

- **addresses-as-configuration** — Make the issuer, Keycloak, gateway and callback addresses configuration instead of constants, in Python and in the Swift signer's endpoint list; a change to accepted security modules, needed before the services can sit on separate hosts. Doing it before the Windows signing helper is written means that helper is written once (Hosted identity services, filed: 0.2.0) The main task. A change to accepted security modules and to the signer's list of addresses, so its plan needs approval and it closes with a live run
- **mcp-departed-caller** — An MCP request whose caller has left is still sent to the MCP gateway: the `/mcp` handler in `components/broker/broker.py` has no watcher for a caller who leaves, where a model request has one (`wait_disconnect` in the gateway's `Invocation`). A tool call can so be made for nobody. There since MCP mode was built; shown by the verifier of `hardware-proof-nonblocking` with the real web server (Local credential broker, filed: 0.11.0)
- **bedrock-midstream-throttle** — A throttle that Bedrock sends in the middle of a stream is answered with 502 where a throttle at the start is answered with 429. The AWS library raises it as `EventStreamError` with the code `throttlingException` in lower case, and `sdk_error` in `components/gateway/bedrock.py` knows only `ThrottlingException`. Shown by the verifier of `bedrock-rejected-reason` with hand-built frames, not yet seen live; since that task the log names it `throttled` (Gateway and inference, filed: 0.11.0)
- **output-limit-one-place** — The 10,000 output tokens the broker's text-only profile asks for is written twice, in `child_env` in the broker and in `manual_claude_check.py`, and no test ties either to what a route allows; a change to one breaks the offline Claude Code checks without any automated test noticing, as happened before 0.10.0 (filed: 0.10.0) From the debt register
- **deck-refresh** — Bring the slide deck (`docs/media/secure-claude-code-deck.pdf`) up to date when the next demo is recorded: it says the helper signs for three addresses, and since `signer-keycloak-endpoint` it is four; it says a session ends after five minutes, and since `broker-token-refresh` an interactive one is renewed for up to an hour. It is a record of the run on 2026-12-08 and true of that day (Sender-constrained access, filed: 0.11.0)

Tentative for the release after that, as before:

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
- Two loose ends in the broker's helper client (`components/broker/hardware_signer.py`), neither reachable today. A request too large to send raises "Hardware signer unavailable" and leaves the helper open and usable; nothing can send one, because a nonce is at most 256 characters and a token is short. A proof from the helper is checked only for being a string of at most 8,192 characters, so one that is not a proof fails later, when it is sent. Key-handling code, so a plan needs approval. Found by the verifier of `signer-invalid-json-close` (Sender-constrained access, filed: 0.11.0)
- A proof being made for a caller who has left is not stopped, and the Secure Enclave helper makes one proof at a time, so later proofs wait behind it: 7.7 seconds in a trial with a helper that took 2 seconds and three callers who left. Needs a helper that answers slowly but correctly; one that does not answer is closed after five seconds. Two possible cures: hold a request until its proof is done, or let the helper be told to give up one proof. Key-handling code, so a plan needs approval. New with `hardware-proof-nonblocking`, found by its verifier (Local credential broker, filed: 0.11.0)
- Add a type checker; the linter added in 0.2.0 covers names and imports only (Gateway and inference, filed: 0.2.0)
- Split identity (Keycloak and the authorization server) and the gateway onto separate hosts, so the signing key and the Bedrock role no longer share a machine (Hosted identity services, filed: 0.2.0)
- Accept an IPv6 host in the addresses file, with one spelling per address, as part of the separate-hosts work above; today the file takes a DNS name or an IPv4 address because every listener is on `127.0.0.1` (decided by the owner on 2026-12-11; Hosted identity services, filed: 0.12.0)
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

- **manual-check-with-addresses** — `manual_claude_check.py --mcp --addresses FILE` runs the plain check and reports success, because it picks its mode by comparing its whole argument list; either take the option properly or refuse extra arguments (filed: 0.12.0)
- **default-policy-other-addresses** — The authorization server started with `--addresses` and without `--exchange-policy` stops with the general "policy configuration invalid" message, because the committed `policy.json` names today's Keycloak; say so in the message or build the default policy from the addresses (filed: 0.12.0)

- **videos-after-renewal** — The three narrated videos under `docs/media` tell the run of 2026-12-08, as the slide deck does, and were not checked for the two statements corrected in the deck: that the helper signs for three addresses (now four) and that a session ends after five minutes (now renewed for up to an hour). Watch them, and re-cut or add a note beside their links if they say so (Sender-constrained access, filed: 0.12.0)
- **host-route-limit-read-as-text** — Accepted risk. The test that ties the text-only profile's output limit to the lab's routes reads `deploy/aws/use-bedrock.sh` as text, so a limit there that depends on a condition or is assigned again later would pass it while the AWS host refuses every text-only request. Found by the verifier of `output-limit-one-place` (Local credential broker, filed: 0.12.0)
- **bedrock-model-not-ready** — Bedrock's `ModelNotReadyException`, which the service sends with status 429 before a stream opens, is answered with 502: `sdk_error` in `components/gateway/bedrock.py` does not list it. A caller that retries on 429 gives up. Found by the verifier of `bedrock-midstream-throttle`, not seen live (Gateway and inference, filed: 0.12.0)
- **departure-hidden-by-extra-bytes** — A caller of the broker who sends anything after a request's body (a stray line end, the start of a second request) and then closes is not noticed: the web server stops reading that connection and reports no close, so the request is still sent with the session's token. True of model and MCP requests alike; needs the session secret; Claude Code does not do it. Shown by the verifier of `mcp-departed-caller` (Local credential broker, filed: 0.12.0)

## Debt register

Known structural debt, each with the pain it causes. Feeds the release-planning
conversation alongside features.

- Strict JSON parsing is duplicated in `oauth-lab/oidc.py` and `oauth-as/foundation.py`; a fix to one can miss the other (filed: 0.1.0)
- The Bedrock request is validated twice, once in the gateway and once in the adapter transport (filed: 0.1.0)
- The MCP gateway imports its token, proof and replay checks from `gateway/gateway.py`, a file named after the other gateway. A neutral shared module would be tidier but means rearranging accepted security code with no change in behavior (filed: 0.3.0)
- The mock LLM's tests use a Starlette test client that warns when it falls back to `httpx`. The warning is hidden, not fixed: the MCP SDK brings `httpx2`, which the test client prefers, so those tests now run on `httpx2` and the warning returns if the SDK is ever removed (filed: 0.1.0, updated: 0.3.0)
