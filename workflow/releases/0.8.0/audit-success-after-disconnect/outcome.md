# Outcome: audit-success-after-disconnect

Release: 0.8.0 · Roadmap line: `audit-success-after-disconnect` · A bug fix · Written 2026-12-06

## The bug

Finding TI-1 of [`verify-tlaplus`](../verify-tlaplus/outcome.md). The gateway
forwards a response in one task while a second task, the watcher, waits for the
client to leave. The web server drops a write to a client that has left without
an error. So when the client left in the same instant the last piece became
ready, the forwarding task wrote it, ended normally, and the request was logged
as `invocation_succeeded`, though the client had received only part.

The owner decided on 2026-12-06 that `invocation_succeeded` means the client got
the whole response.

## The fix

In `Invocation.__call__` in `components/gateway/gateway.py`:

- The watcher notes that the client left, in a variable the forwarding task can
  read.
- Before its last write the forwarding task gives the watcher one turn
  (`await asyncio.sleep(0)`), so that a client that left just now has been
  noted.
- Straight after every write it reads the note, and reports a disconnect if the
  client left.

Nothing is awaited between the last write and that read. This is what keeps a
complete response a success: the web server tells the watcher "disconnected"
when a response is complete as well, but the watcher cannot act on it until the
forwarding task waits for something, and it no longer does.

The Bedrock path and the broker use the same class and get the same fix. The
MCP gateway has its own code and is not changed.

No change to token validation, DPoP, replay protection, key handling or the
broker's local boundary. The change is on every response path of the LLM
gateway and the broker, so a live lab run was done before the task closed; see
below.

## What stays as it was

A client whose departure the web server has not yet seen, or who leaves after
the operating system has accepted the last piece, is logged as a success. On
Linux a client that read nothing of a 960 kB response and closed was logged as
a success, because the whole response fitted in the operating system's buffers.
The gateway cannot know what a client read. Said in
[when a request fails](../../../../docs/concepts/when-a-request-fails.md).

## How it was shown

- The test that was marked as expected to fail is an ordinary test, in both
  orders of waking the two tasks, and for both forms of a last piece (with and
  without the `more_body` field). A second test covers a client that leaves
  while the last write waits for a slow reader.
- Three mutants in the model checking list break the fix and each fails a
  test: the note is not read (`O-INVOKE-4a`), the watcher gets no turn
  (`O-INVOKE-4b`), only one form of last piece is treated as last
  (`O-INVOKE-4c`). A fourth puts a wait after the last write and fails the
  complete-response tests (`O-INVOKE-5d`). 9 mutants, 9 caught.
- The model has the fix as a switch, `AskBeforeLastWrite`. The main
  configuration now also checks "a logged success gave the whole response to a
  client that was there" and holds it. With the switch off the rule breaks, as
  before the fix. `check.py Invocation`: 13 checks, 13 as expected.
- Through the real web server, with the probes from the `verify-tlaplus` run
  and the verifier's: a client that left before the last piece, 30 of 30 logged
  `client_disconnected` (before the fix, `invocation_succeeded`); a client that
  stays, 300 of 300 and 1,440 of 1,440 logged as a success.

## The independent verifier

Verdict: "holds with caveats". It found no complete response logged as a
disconnect in about 6,000 requests through the real web server, covering the
gateway, Bedrock and broker classes, streamed and not, slow readers, pipelined
requests and HTTP/1.0.

| Finding | Answer |
| --- | --- |
| A client that leaves while the last write waits inside the web server for a slow reader was still logged as a success: 5 of 5 on this Mac with a 960 kB piece. The first version of the fix asked the watcher only before the write | Fixed. The note is now read after the write instead. The verifier's probe gives `client_disconnected` 5 of 5, and a test and mutant `O-INVOKE-4a` cover it. The one check after the write replaced the check before it, which had become redundant |
| No test covered the last piece in the form a streamed response uses (`more_body: False`); a mutant that skipped it survived | Fixed: the test runs with both forms, and the mutant is `O-INVOKE-4c` |
| The concept page still showed the bug as current and the decision as open | Fixed: the page shows the order before and after |
| When the client leaves in the same instant the model server finishes, the connection to the model server can stay taken in the HTTP client's pool: 1 to 5 in 150 requests on this Mac, with and without the fix; none on Linux | Not from this change. Filed on the backlog |
| The new turn for the watcher sits between the headers and the body of a response that is not streamed. If the 60-second limit fires in exactly that turn, the error answer does not match the declared length and the web server reports a protocol error. Forced only by stretching the wait | Accepted. The window is one turn of the event loop at the 60-second mark, the event is the timeout and not a success, and the connection to the model server is closed |
| The model writes a piece, closes the connection and ends the task in one step, so it can show neither the slow-reader case nor the pool case. It also has no counterpart to "asked without a turn" | Left as it is and said here: those cases are covered by the tests and probes on the real code. A model with the write split in two belongs with the backlog line on orders not modelled |
| Not tried: the slow-reader case through TLS, and the web server's other HTTP parser (`httptools`, not installed here) | Noted here only |

## Checks run

Offline, on this Mac (Python 3.14.7), 2026-12-06: gateway 362 passed; broker
152 passed, 15 skipped (hardware signer) and 2 expected failures (finding F-5,
still open); lint and the documentation check pass.

Offline, on Linux in a `python:3.12-slim` container (Python 3.12.16), from an
export of the commit under the home folder: gateway 361 passed and 1 skipped;
broker 152 passed, 15 skipped and 2 expected failures.

The probes through the real web server were rerun on this Mac on the final
code. A client that stays: 300 of 300 with a kept-alive connection to the model
server, 300 of 300 with a closed one, and 1,440 of 1,440, all logged as a
success. The verifier's wider probe: 4,204 successes and 116 disconnects, every
disconnect a client of the probe that left early, the same pattern as on the
code before the fix.

## The live lab run

Done on 2026-12-06 on this Mac, from a fresh clone of the branch at commit
`1456adc` under the home folder, with the quickstart's blocks pasted as
documented: a new lab, Keycloak in Docker, the mock model, the authorization
server, the gateway over TLS, and the broker launching the real Claude Code.
The owner signed in to Keycloak as `synthetic-employee`.

- The broker printed the documented lines, ending in
  `event=invocation_succeeded` and `MOCK_OK — Local inference working`, and
  exited with 0.
- The gateway logged one `dpop_nonce_required` and one `invocation_succeeded`;
  the authorization server one `dpop_nonce_required` and one
  `exchange_succeeded`. No `client_disconnected`, no error and no traceback in
  any of the four logs.

This shows the thing the fix could have broken: a complete response through TLS
to the real client is still logged as a success, in the gateway and in the
broker. It was one request. A client that leaves early was not tried live; that
case rests on the tests and on the probes through the real web server above.

The lab's keys and certificates, the Keycloak container and the clone were
removed afterwards.
