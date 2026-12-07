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

## Current release: 0.8.0

Target: not set · Theme: stronger verification — two methods that look for the cases nobody thought of (a third, Lean, was planned and then skipped), built as project skills and run by us, and what they find

| Task | Capability | Status | Artifacts |
|------|------------|--------|-----------|
| verify-properties | Verification evidence | shipped | [workflow/releases/0.8.0/verify-properties/](releases/0.8.0/verify-properties/) |
| sampling-value-overflow | Gateway and inference | shipped | [workflow/releases/0.8.0/sampling-value-overflow/](releases/0.8.0/sampling-value-overflow/) |
| unplanned-error-kinds | Gateway and inference | shipped | [workflow/releases/0.8.0/unplanned-error-kinds/](releases/0.8.0/unplanned-error-kinds/) |
| broker-infinity-rewrite | Local credential broker | shipped | [workflow/releases/0.8.0/broker-infinity-rewrite/](releases/0.8.0/broker-infinity-rewrite/) |
| verify-tlaplus | Verification evidence | shipped | [workflow/releases/0.8.0/verify-tlaplus/](releases/0.8.0/verify-tlaplus/) |
| bedrock-lock-leak | Gateway and inference | shipped | [workflow/releases/0.8.0/bedrock-lock-leak/](releases/0.8.0/bedrock-lock-leak/) |
| audit-success-after-disconnect | Gateway and inference | shipped | [workflow/releases/0.8.0/audit-success-after-disconnect/](releases/0.8.0/audit-success-after-disconnect/) |
| sign-in-replay-per-token | Sign-in and token issuance | shipped | [workflow/releases/0.8.0/sign-in-replay-per-token/](releases/0.8.0/sign-in-replay-per-token/) |

What each task is, in build order. A friend of the owner ran these three methods
against release 0.7.0 and sent a summary on 2026-12-06: no serious problem, four
low-severity findings. Only the summary reached us, so each task writes its skill
here from scratch and uses the summary as a list of rules and findings to
reproduce. The two verification tasks change no application code. A finding we
reproduce gets a test that is expected to fail and its own row in this table.
The owner decided on 2026-12-06 that all six fixes below ship in 0.8.0, skipped
`verify-lean`, and accepted one finding without a fix.

- **verify-properties** — A project skill, `verify-properties`, for property-based tests with the Hypothesis library (one new pinned development dependency), and its first run. A property test states a rule that must hold for every input and lets the tool generate thousands of inputs to break it. The run covers the rules that judge one request at a time: tokens, DPoP proofs, nonces, the replay store in one process, the MCP tool rules, the Bedrock request translation and the broker's local boundary. Each rule is shown able to fail by breaking the code on purpose. Finding to reproduce: a huge number as `temperature` or `top_p` gives a 500 where a 400 is due (`prepare` in `components/gateway/bedrock.py`). The tests touch accepted security modules only by importing them
- **verify-tlaplus** — A project skill, `verify-tlaplus`, for model checking with TLA+ in Docker, and its first run. A small model of the moving parts is written and a tool tries every order of events in it. The run covers what depends on timing: the replay store shared by several processes, the Bedrock worker thread and its one-at-a-time lock, a client that disconnects mid-stream, and the broker's MCP relay. Each finding is then reproduced by a test on the real code. Findings to reproduce: the Bedrock slot is never freed if the worker thread cannot start, and a client that left mid-stream can be logged as `invocation_succeeded`
- **verify-lean** — Not done. The owner decided on 2026-12-06 to skip the machine-checked proof in Lean of the replay store's accept-once rule: its one finding, a second ID token from the same sign-in exchanged after about 65 seconds, was reproduced by `verify-tlaplus` in a model and on the code, and is filed as `sign-in-replay-per-token`. Lean had been judged out of proportion for a lab on 2026-11-30
- **bedrock-lock-leak** — A bug fix. `handle_async_request` in `components/gateway/bedrock.py` takes the one-at-a-time lock and then starts a worker thread, and only the worker freed the lock. If the thread could not start, which Python reports when the process is out of threads, every later Bedrock request got a 429 until the gateway restarted. The handler now frees the lock, writes one log line and answers 503. One test that was marked as expected to fail is an ordinary test. Found by the friend's run and reproduced in `verify-tlaplus`, in the model and on the code (finding TF-1)
- **audit-success-after-disconnect** — A bug fix. The owner decided on 2026-12-06 that `invocation_succeeded` means the client got the whole response. A client that left just as the last piece of a response became ready, or while the last write waited for a slow reader, was logged as `invocation_succeeded`, though it received only part: the web server drops a write to a client that has left without an error. `Invocation.__call__` in `components/gateway/gateway.py` now gives the watcher a turn before the last write and asks it straight after, and logs `client_disconnected`. The same code serves the Bedrock path and the broker. A complete response is still a success. A client whose departure the web server has not yet seen, or who leaves after the operating system accepted the last piece, is still logged as a success; no code can tell. The test that was marked as expected to fail is an ordinary test, with one more beside it. Found by the friend's run and reproduced in `verify-tlaplus` (finding TI-1)
- **sign-in-replay-per-token** — A bug fix. The owner decided on 2026-12-06 that one sign-in gives one exchange per target, however many ID tokens carry its nonce. The authorization server remembered a sign-in by its nonce for about 65 seconds, as long as one ID token can be offered, so a second ID token from the same sign-in was accepted after that: 200, 400, then 200. It now keeps the record for as long as a session lasts in the lab's Keycloak realm, 10 hours, plus the 60 seconds a token may be offered; the realm file states the 10 hours and a test checks the two agree. An identity provider with longer sessions is not covered, listed in the root `README.md` under Known limitations. It was not shown that Keycloak issues a second ID token with the same nonce; in the lab it cannot. The test that was marked as expected to fail is an ordinary test for both targets. Found by the friend's run with Lean; reproduced in `verify-tlaplus` (finding L-1)
- **relay-unnamed-tool-call** — Not done. The owner decided on 2026-12-06 to accept finding TR-1: the broker goes by the `Mcp-Method` header alone to know that a request is a tool call, so a tool call sent without the header and refused by the MCP gateway does not turn the exit code to 1. Claude Code sends the header. Listed in the root `README.md` under Known limitations, with a test that pins the behavior
- **sampling-value-overflow** — A bug fix. A whole number of about 1.8 × 10^308 or more, positive or negative, as `temperature` or `top_p` made `prepare` in `components/gateway/bedrock.py` raise `OverflowError`, and the caller got a 500 where a 400 was due. `prepare` now checks the range alone, which never raises. Seven tests that were marked as expected to fail are ordinary tests. Found by the friend's run and reproduced in `verify-properties` (finding F-1)
- **unplanned-error-kinds** — A bug fix in three places where an odd input raised an error of a kind nobody planned for. A tool policy file or a Bedrock routes file nested very deep now stops start-up with the one-line message instead of a traceback: the reader both gateways share answers "nested too deep" the way it answers any unreadable body. A Bedrock reply whose `stopReason` is a list or an object is refused as planned. Eleven tests, nine of which were marked as expected to fail. Found in `verify-properties` (findings F-2, F-3 and F-4)
- **broker-infinity-rewrite** — A bug fix. When a request body has an inline system message, the broker writes the body out again, and a number too large for a float, such as `1e999`, came out as `Infinity`, which is not JSON; the gateway refused it with a 400. `mock_compatible_body` in `components/broker/broker.py` now refuses such a body itself: a 400, the audit event `unsupported_number`, and nothing sent to the gateway. Without an inline system message the same body is still passed on unchanged and accepted. The two tests that were marked as expected to fail are ordinary tests. Found by the verifier in `verify-properties` (finding F-5)

## Next release (tentative)

- Tool use in the Bedrock adapter, then a real model choosing to call an MCP tool, moved here from first place by the owner's choice on 2026-12-06 so that verification comes first (MCP gateway)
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
- An automated mutation tool such as mutmut, to do the break-it-on-purpose step across a whole file; what is left of the stronger-verification line after 0.8.0 took its property tests, TLA+ model and Lean proof. A protocol verifier (Tamarin or ProVerif) only if more is wanted after that. Low priority by the owner's choice on 2026-11-30 (Verification evidence, filed: 0.4.0)
- Two functions rely on the reader that runs before them: `prepare` in `bedrock.py` and `mock_compatible_body` in the broker pass on the reader's own errors when given bytes `read_messages` would have refused, and `BedrockTransport.handle_async_request` catches `ValueError`, `TypeError` and `KeyError` around `prepare` but not `FoundationError`. Nothing reaches them that way today. Decide whether each should refuse such bytes itself, so that a later caller cannot forget the reader. Noticed in `verify-properties` (Gateway and inference, filed: 0.8.0)
- A tool server's reply nested just under the JSON reader's limit is read by the MCP gateway, logged as a success, and then cannot be written out: the caller gets a 500 and no failure is logged. The reply is built outside the handler's error handling in `mcp`, `components/gateway/mcp_gateway.py`, and writing needs more stack than reading. Seen by the verifier of `unplanned-error-kinds` at a depth of about 9,970 on Python 3.12 and about 24,770 on 3.14 (MCP gateway, filed: 0.8.0)
- Orders of events `verify-tlaplus` did not model or test. If the gateway's main task for a request is cancelled a second time while it is cleaning up, no audit event is written and the connection to the model server may stay open; the verifier showed it with a probe, and the realistic trigger is a server shutting down. Two wrong audit labels were seen by reading only: a client that reads slowly until the 60-second limit is logged as a model-server timeout, and a close that fails during a disconnect is logged as a model-server failure (Gateway and inference, filed: 0.8.0)
- Property rules for the three parsers `verify-properties` left out: `exchange.read_form`, `mcp_gateway.read_request` and `oidc.validate_id_token`. The friend's run left them out too; the example tests cover them (Verification evidence, filed: 0.8.0)
- When a client leaves in the same instant the model server finishes, the cancel can land inside the close of the connection to the model server, and the connection stays taken in the HTTP client's pool of 100 for good: 1 to 5 in 150 such requests on this Mac, none on Linux in Docker. `Invocation.__call__` in `components/gateway/gateway.py`; there before 0.8.0. The `Invocation` model cannot show it, because the close is one step there. Found by the verifier of `audit-success-after-disconnect` (Gateway and inference, filed: 0.8.0)
- A request body with an inline system message and a value nested about 63,000 to 118,000 deep, under the size limit, is read by the broker but cannot be written back: on Python 3.14 the JSON writer raises `RecursionError`, the caller gets a 500 and the log says `invocation_failed`. Nothing is sent to the gateway. `mock_compatible_body` in `components/broker/broker.py`; there before 0.8.0, and not seen on Python 3.12. The reader both gateways share got the same fix in `unplanned-error-kinds`. On the broker's local side, so its plan needs approval. Found by the verifier of `broker-infinity-rewrite` (Local credential broker, filed: 0.8.0)
- Read the bills, in the AWS billing console: what AWS charged for the 0.5.0, 0.6.0 and 0.7.0 runs, and the November 2026 bill for the 0.2.0 run. Owed since 0.6.0; the owner's to read, and each run's charge appears a day after it (Hosted identity services, filed: 0.7.0)
- Reachability of the local lab's own services from a second device, the half of the 0.2.0 check that `two-mac-live-run` did not do: the lab running on one Mac, a second Mac on a network that lets devices reach each other, and a listener opened on purpose as a control. Left for later by the owner's choice on 2026-12-06 (Sender-constrained access, filed: 0.7.0)
- The gateway's README does not say what a wrong proof key gets: a model token presented with a proof key other than its own is refused with `invalid_dpop_proof`, where a reader may expect `invalid_token`. The walkthrough page shows it; say which name means what in the gateway's README too. Noticed in `two-mac-live-run` (Sender-constrained access, filed: 0.7.0)

## Debt register

Known structural debt, each with the pain it causes. Feeds the release-planning
conversation alongside features.

- Strict JSON parsing is duplicated in `oauth-lab/oidc.py` and `oauth-as/foundation.py`; a fix to one can miss the other (filed: 0.1.0)
- The Bedrock request is validated twice, once in the gateway and once in the adapter transport (filed: 0.1.0)
- The MCP gateway imports its token, proof and replay checks from `gateway/gateway.py`, a file named after the other gateway. A neutral shared module would be tidier but means rearranging accepted security code with no change in behavior (filed: 0.3.0)
- The mock LLM's tests use a Starlette test client that warns when it falls back to `httpx`. The warning is hidden, not fixed: the MCP SDK brings `httpx2`, which the test client prefers, so those tests now run on `httpx2` and the warning returns if the SDK is ever removed (filed: 0.1.0, updated: 0.3.0)
