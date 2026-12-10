# Outcome: hardware-proof-nonblocking

Consumes: [spec.md](spec.md), [plan.md](plan.md)

## What was built

`sign` in `components/broker/broker.py` is now a coroutine. It asks the signer for
a proof on a worker thread (`asyncio.to_thread`) and the event loop goes on while
the answer is waited for, up to five seconds with the Secure Enclave helper.

Four details keep the wait safe:

- each caller (`BrokerInvocation.open_upstream`, `forward_mcp`) reads the session's
  token once, before the wait, and uses that value for the `Authorization` header
  and for the proof;
- `check_active` runs again when the proof arrives, so nothing is sent for a
  session that ended meanwhile;
- a signer failure marks the session as ended on the worker thread itself, so it
  is recorded when the caller has gone;
- `run` closes the helper before the event loop ends, so the broker's end does not
  wait for a proof nobody wants. This one was added after the verifier's pass.

The session's lock is where it was: requests to a gateway go out one at a time.

No diagram was added: what is on the wire, and who holds what, did not change.

## Decided on the owner's behalf

- **No live lab run for this task**, as the approved plan recommended. The
  release's closing run on AWS uses an interactive session with the Secure Enclave
  helper and exercises this path live.
- **Two limits accepted and filed on the backlog**, see the verifier's findings 1
  and 3 below.

## The verifier's findings and the answers

An independent verifier tried to refute the claim of done on 2026-12-10.

1. **An MCP request whose caller leaves during the wait is still sent.** True, and
   it was so before this task: the web server does not cancel a request whose
   caller left, and only model requests are watched. My test had "left" by
   cancelling the request's task, which the real server never does, so it proved
   nothing. Answer: the test is replaced by one with the real web server and a
   real connection, for a model request; the spec and the README now say that MCP
   requests are not covered; filed on the backlog.
2. **Three deliberate mistakes went unnoticed**: the worker thread reading the
   token from the session, the session's lock released during the wait, and no
   lock at all on model requests. Answer: three tests added (a thread that starts
   late, and a second request that must ask for no proof while the first waits,
   in all four pairings of model and MCP). All three mistakes now fail tests.
3. **Proofs for callers who left can queue up**, and the broker's end waited for
   them. New with this task. Answer in two parts. The end: `run` now closes the
   helper before the event loop ends, with a test. During a session: accepted and
   filed; it needs a helper that answers slowly but correctly and several callers
   leaving in a row, and a helper that does not answer is closed after five
   seconds.
4. **"The older token is valid for two more minutes" is not always true.** A
   renewal that succeeds in the old tokens' last seconds leaves a waiting request
   with an expired token; the gateway refuses it. Answer: the spec and the README
   now say "normally", and what happens otherwise. No security effect; a slow
   proof could outlast a token before this task too.

Held under attack: the header and the proof's `ath` stay a matched pair across a
renewal and a nonce retry; a departed model caller is noticed under the real web
server; the software key is safe across threads (8 threads, 500 proofs each); a
failure crosses from the thread intact; the deadline on a request still applies
during the wait.

## Deliberate mistakes tried

Each was made in `broker.py`, the new test file was run, and the file was restored.

| Mistake | Tests that failed |
|---|---|
| A blocking call again | 17 |
| No second `check_active` | 4 |
| `Authorization` written from the session after the wait, model request | 2 |
| The same, MCP request | 2 |
| The worker thread reads the token from the session | 2 |
| The failure noted by the caller, not on the thread | 1 |
| No session lock on model requests | 3 |
| The session's lock released during the wait | 2 |
| The helper not closed before the loop ends | 1 |

One more was tried and is not a mistake: reading `session.token` twice in the one
expression that builds the headers. Both reads happen before the wait starts, with
no step of the event loop between them. The code reads it once anyway, so that the
next change cannot separate them.

## Checks

All offline, at the last code commit, on 2026-12-10.

- Suites on this Mac: mock-llm 27, mock-mcp 28, oauth-lab 86 (23 skipped, live
  Keycloak), oauth-as 257, gateway 621, broker 263 (20 skipped, hardware signer),
  tools 185. All passed.
- The `broker` suite with the hardware tests, against the real helper built on this
  Mac: 283 passed, none skipped.
- The `broker` suite on Linux with Python 3.12 in a container: 263 passed, 20
  skipped; the new test file ten more times in a row, all passed.
- The three checks with the installed Claude Code (`manual_claude_check.py` with no
  option, `--mcp`, `--bedrock-mcp`): all passed.
- `uv run ruff check` and `uv run python tools/check_docs.py`: passed.
- No live lab run, see above.
